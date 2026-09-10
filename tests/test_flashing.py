import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from openmaxfire.client import MaxFireClient
from openmaxfire.backup import save_json_document
from openmaxfire.errors import SafetyInterlockError, UnsupportedControllerError, VerificationError
from openmaxfire.firmware import FirmwareImage
from openmaxfire.flashing import (
    LOADER_BAUDRATE,
    LOADER_BOOT_WINDOW_ESTIMATE_SECONDS,
    FlashJournal,
    FlashSessionState,
    FlashSessionStatus,
    FlashSafetyInterlocks,
    LiveLoaderPolicy,
    approve_live_firmware,
    execute_loader_rehearsal,
    execute_live_loader_plan,
    delegate_recovery_source,
    load_recovery_bundle,
    prepare_live_flash,
    prepare_recovery_flash,
    preserve_recovery_bundle,
    qualify_flash_preparation,
    recover_live_loader_completion,
    wait_for_application_ready,
    verify_post_flash,
    validate_live_transition,
)
from openmaxfire.loader import LoaderAttemptOutcome
from openmaxfire.simulator import (
    SimulatedController,
    SimulatedFlashSessionTransport,
    SimulatedLoaderFaults,
    SimulatedLoaderTransport,
    SimulatedTransport,
    default_eeprom,
)
from openmaxfire.profiles import PROFILES_BY_KEY


ROOT = Path(__file__).resolve().parents[1]
FW206 = ROOT / "reverse-engineering/firmware/2.06/extracted/Bixby_02060021_Downloader.hex"
FW206_PICKIT = ROOT / "reverse-engineering/firmware/2.06/extracted/Bixby_02060021_PICkit.hex"
FW270 = ROOT / "reverse-engineering/firmware/2.70/extracted/Bixby_0270_070206.hex"


def safe_interlocks(**overrides):
    values = {
        "cold_expendable_bench_target": True,
        "igniters_physically_unplugged": True,
        "actuator_loads_physically_unplugged": True,
        "verified_isolated_j3_wiring": True,
        "j3_pin3_voltage": 4.95,
        "ftdi_vcc_host_side_only": True,
        "ftdi_control_wires_disconnected": True,
        "host_target_grounds_isolated": True,
        "manual_reset_method_ready": True,
        "pickit_disconnected": True,
        "pickit_recovery_tested_on_spare": True,
        "computer_power_stable": True,
        "target_power_stable_during_write": True,
        "calibration_plan_ready": True,
        "downgrade_stale_flash_accepted": False,
    }
    values.update(overrides)
    return FlashSafetyInterlocks(**values)


class FakeSleepInhibitor:
    backend = "test.sleep-inhibitor"

    def __enter__(self):
        return self

    def ensure_active(self):
        return None

    def __exit__(self, exc_type, exc, traceback):
        return None


class LiveFlashingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = FirmwareImage.load(FW206)
        cls.safety = safe_interlocks()
        client = MaxFireClient(
            SimulatedTransport(SimulatedController("fw202-format04"))
        )
        try:
            cls.preparation = prepare_live_flash(
                client,
                cls.image,
                port="SIM0",
                current_baudrate=9600,
                interlocks=cls.safety,
                request_delay=0,
            )
        finally:
            client.close()

    def test_only_exact_authenticated_downloader_images_are_approved(self):
        approved = approve_live_firmware(self.image)
        self.assertEqual(approved.target_profile_key, "fw206-format05")
        self.assertEqual(approved.application_baudrate, 9600)
        with self.assertRaises(VerificationError):
            approve_live_firmware(FirmwareImage.load(FW206_PICKIT))

        tiny = b":020000000000FE\n:00000001FF\n"
        with self.assertRaises(UnsupportedControllerError) as raised:
            approve_live_firmware(
                FirmwareImage.parse(tiny, filename="Bixby_0273_Downloader.hex")
            )
        self.assertIn("contact@openmaxfire.com", str(raised.exception))

    def test_forward_upgrades_cannot_skip_preserved_vendor_generations(self):
        validate_live_transition("2.02", "2.06")
        validate_live_transition("2.06", "2.70")
        validate_live_transition("2.70", "2.71")
        with self.assertRaises(VerificationError):
            validate_live_transition("2.71", "2.06")
        with self.assertRaises(VerificationError):
            validate_live_transition("2.06", "2.06")
        with self.assertRaises(VerificationError):
            validate_live_transition("2.02", "2.70")
        with self.assertRaises(VerificationError):
            validate_live_transition("2.06", "2.71")

    def test_preflight_requires_exact_identity_backup_and_human_interlocks(self):
        client = MaxFireClient(
            SimulatedTransport(SimulatedController("fw202-format04"))
        )
        try:
            with self.assertRaises(SafetyInterlockError) as raised:
                prepare_live_flash(
                    client,
                    self.image,
                    port="SIM0",
                    current_baudrate=9600,
                    interlocks=FlashSafetyInterlocks(),
                    request_delay=0,
                )
        finally:
            client.close()
        self.assertIn("igniters", str(raised.exception))
        self.assertIn("hazardous actuator loads", str(raised.exception))
        self.assertIn("spare PIC", str(raised.exception))

    def test_complete_live_protocol_uses_9600_and_pic_side_verification(self):
        transport = SimulatedLoaderTransport()
        result = execute_live_loader_plan(
            transport,
            self.preparation,
            interlocks=self.safety,
            policy=LiveLoaderPolicy(retry_delay=0),
        )
        self.assertTrue(result.successful)
        self.assertTrue(result.pic_side_blocks_verified)
        self.assertEqual(result.blocks_completed, result.blocks_total)
        self.assertEqual(transport.writes[0], b"\xEA")
        self.assertEqual(transport.writes[-1], b"\xED")
        self.assertTrue(transport.application_running)

    def test_live_protocol_settles_after_identify_before_first_program_frame(self):
        transport = SimulatedLoaderTransport()
        with mock.patch("openmaxfire.flashing.time.sleep") as sleep:
            result = execute_live_loader_plan(
                transport,
                self.preparation,
                interlocks=self.safety,
                policy=LiveLoaderPolicy(
                    retry_delay=0,
                    post_identify_settle_delay=2.0,
                    response_timeout=2.0,
                ),
            )
        self.assertTrue(result.successful)
        sleep.assert_any_call(2.0)
        self.assertEqual(transport.writes[0], b"\xEA")
        self.assertEqual(transport.writes[1][0], 0xE3)

    def test_live_loader_policy_rejects_invalid_settle_delay(self):
        for value in (-0.01, 5.01, True, float("inf"), float("nan")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    LiveLoaderPolicy(post_identify_settle_delay=value)

    def test_live_loader_policy_bounds_probe_timeout(self):
        self.assertEqual(LiveLoaderPolicy(probe_timeout=0.005).probe_timeout, 0.005)
        for value in (0, 0.0009, 0.0501, True, float("inf"), float("nan")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    LiveLoaderPolicy(probe_timeout=value)

    def test_identify_retry_delay_is_independent_and_bounded(self):
        self.assertEqual(LiveLoaderPolicy().identify_retry_delay, 0.0)
        self.assertEqual(
            LiveLoaderPolicy(identify_retry_delay=0.050).identify_retry_delay,
            0.050,
        )
        for value in (-0.001, 0.0501, True, float("inf"), float("nan")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    LiveLoaderPolicy(identify_retry_delay=value)

    def test_rehearsal_uses_identify_delay_not_block_retry_delay(self):
        transport = SimulatedLoaderTransport(
            faults=SimulatedLoaderFaults(identify_failures=1)
        )
        with mock.patch("openmaxfire.flashing.time.sleep") as sleep:
            result = execute_loader_rehearsal(
                transport,
                self.preparation,
                interlocks=self.safety,
                policy=LiveLoaderPolicy(
                    identify_attempts=2,
                    identify_retry_delay=0.007,
                    retry_delay=0.031,
                ),
            )
        self.assertTrue(result.successful)
        sleep.assert_called_once_with(0.007)

    def test_default_identify_loop_adds_no_retry_sleep(self):
        transport = SimulatedLoaderTransport(
            faults=SimulatedLoaderFaults(identify_failures=1)
        )
        with mock.patch("openmaxfire.flashing.time.sleep") as sleep:
            result = execute_loader_rehearsal(
                transport,
                self.preparation,
                interlocks=self.safety,
                policy=LiveLoaderPolicy(identify_attempts=2),
            )
        self.assertTrue(result.successful)
        sleep.assert_not_called()

    def test_non_writing_loader_rehearsal_sends_only_ea_and_ed(self):
        transport = SimulatedLoaderTransport()
        result = execute_loader_rehearsal(
            transport,
            self.preparation,
            interlocks=self.safety,
            policy=LiveLoaderPolicy(retry_delay=0),
        )
        self.assertTrue(result.successful)
        self.assertEqual(transport.writes, [b"\xEA", b"\xED"])
        self.assertEqual(transport.blocks_accepted, 0)
        self.assertTrue(transport.application_running)

    def test_application_readiness_waits_for_passive_periodic_telemetry(self):
        class PassiveTransport:
            def __init__(self):
                self.incoming = bytearray(
                    b"\xE4stale-loader-byte\nCR0000\nT0800\n"
                )
                self.writes = []

            def write(self, data):
                self.writes.append(bytes(data))

            def read(self, size=1):
                if not self.incoming:
                    return b""
                chunk = bytes(self.incoming[:size])
                del self.incoming[:size]
                return chunk

            def close(self):
                return None

        transport = PassiveTransport()
        client = MaxFireClient(transport)
        evidence = wait_for_application_ready(client, timeout=0.1)
        self.assertEqual(evidence.frame_kind, "T")
        self.assertEqual(evidence.raw, b"T0800")
        self.assertEqual(evidence.ignored_frames, 2)
        self.assertEqual(evidence.to_dict()["host_transmissions"], 0)
        self.assertEqual(transport.writes, [])

    def test_application_readiness_timeout_never_transmits(self):
        class SilentTransport:
            def __init__(self):
                self.writes = []

            def write(self, data):
                self.writes.append(bytes(data))

            def read(self, size=1):
                return b""

            def close(self):
                return None

        transport = SilentTransport()
        client = MaxFireClient(transport)
        with self.assertRaisesRegex(
            TimeoutError, "no CR00 or other application request was transmitted"
        ):
            wait_for_application_ready(client, timeout=0.001)
        self.assertEqual(transport.writes, [])

    def test_rehearsal_rejects_simulator_subclass_before_loader_traffic(self):
        class PhysicalLookalike(SimulatedLoaderTransport):
            pass

        transport = PhysicalLookalike()
        with self.assertRaisesRegex(SafetyInterlockError, "physical loader traffic"):
            execute_loader_rehearsal(
                transport,
                self.preparation,
                interlocks=self.safety,
            )
        self.assertEqual(transport.writes, [])

    def test_rehearsal_makes_probe_audit_durable_before_ed(self):
        operations = []

        class OrderingAudit:
            buffered = True

            def record(self, direction, data):
                operations.append(("audit", direction, bytes(data)))

            def sync_durable(self):
                operations.append(("sync",))

        audit = OrderingAudit()
        transport = SimulatedLoaderTransport()
        original_write = transport.write

        def record_wire_write(data):
            operations.append(("wire", bytes(data)))
            original_write(data)

        with mock.patch.object(transport, "write", side_effect=record_wire_write):
            result = execute_loader_rehearsal(
                transport,
                self.preparation,
                interlocks=self.safety,
                policy=LiveLoaderPolicy(retry_delay=0),
                audit=audit,
            )

        self.assertTrue(result.successful)
        wire_ea = operations.index(("wire", b"\xEA"))
        audit_ea = operations.index(("audit", "tx", b"\xEA"))
        sync = operations.index(("sync",))
        audit_ed = operations.index(("audit", "tx", b"\xED"))
        wire_ed = operations.index(("wire", b"\xED"))
        self.assertLess(wire_ea, audit_ea)  # EA timestamp follows serial flush.
        self.assertLess(audit_ea, sync)
        self.assertLess(sync, audit_ed)
        self.assertLess(audit_ed, wire_ed)  # ED retains pre-write persistence.
        self.assertFalse(audit.buffered)

    def test_live_flash_makes_probe_audit_durable_before_first_e3(self):
        operations = []

        class OrderingAudit:
            buffered = True

            def record(self, direction, data):
                operations.append(("audit", direction, bytes(data)))

            def sync_durable(self):
                operations.append(("sync",))

        audit = OrderingAudit()
        transport = SimulatedLoaderTransport()
        original_write = transport.write

        def record_wire_write(data):
            operations.append(("wire", bytes(data)))
            original_write(data)

        with mock.patch.object(transport, "write", side_effect=record_wire_write):
            result = execute_live_loader_plan(
                transport,
                self.preparation,
                interlocks=self.safety,
                policy=LiveLoaderPolicy(retry_delay=0),
                audit=audit,
            )

        self.assertTrue(result.successful)
        sync = operations.index(("sync",))
        audit_e3 = next(
            index
            for index, operation in enumerate(operations)
            if operation[0:2] == ("audit", "tx") and operation[2][0] == 0xE3
        )
        wire_e3 = next(
            index
            for index, operation in enumerate(operations)
            if operation[0] == "wire" and operation[1][0] == 0xE3
        )
        self.assertLess(sync, audit_e3)
        self.assertLess(audit_e3, wire_e3)
        self.assertFalse(audit.buffered)

    def test_failed_rehearsal_syncs_exhausted_probe_evidence_without_ed(self):
        operations = []

        class OrderingAudit:
            buffered = True

            def record(self, direction, data):
                operations.append(("audit", direction, bytes(data)))

            def sync_durable(self):
                operations.append(("sync",))

        transport = SimulatedLoaderTransport(
            faults=SimulatedLoaderFaults(identify_failures=2)
        )
        result = execute_loader_rehearsal(
            transport,
            self.preparation,
            interlocks=self.safety,
            policy=LiveLoaderPolicy(identify_attempts=2, retry_delay=0),
            audit=OrderingAudit(),
        )

        self.assertFalse(result.successful)
        self.assertEqual(transport.writes, [b"\xEA", b"\xEA"])
        self.assertEqual(operations[-1], ("sync",))

    def test_failed_probe_audit_barrier_blocks_first_e3(self):
        class FailedBarrierAudit:
            buffered = True

            def record(self, _direction, _data):
                return None

            def sync_durable(self):
                raise OSError("simulated fsync failure")

        transport = SimulatedLoaderTransport()
        result = execute_live_loader_plan(
            transport,
            self.preparation,
            interlocks=self.safety,
            policy=LiveLoaderPolicy(retry_delay=0),
            audit=FailedBarrierAudit(),
        )

        self.assertFalse(result.successful)
        self.assertEqual(transport.writes, [b"\xEA"])
        self.assertIn("could not be made durable", result.message)
        self.assertTrue(
            any("fsync failure" in error for error in result.diagnostic_errors)
        )

    def test_probe_miss_journal_is_deferred_until_after_timing_barrier(self):
        operations = []

        class OrderingAudit:
            buffered = True

            def record(self, direction, data):
                operations.append(("audit", direction, bytes(data)))

            def sync_durable(self):
                operations.append(("sync",))

        class OrderingJournal:
            def record(self, event, **_fields):
                operations.append(("journal", event))

        transport = SimulatedLoaderTransport(
            faults=SimulatedLoaderFaults(identify_failures=1)
        )
        original_write = transport.write

        def record_wire_write(data):
            operations.append(("wire", bytes(data)))
            original_write(data)

        with mock.patch.object(transport, "write", side_effect=record_wire_write):
            result = execute_live_loader_plan(
                transport,
                self.preparation,
                interlocks=self.safety,
                policy=LiveLoaderPolicy(retry_delay=0),
                audit=OrderingAudit(),
                journal=OrderingJournal(),
            )

        self.assertTrue(result.successful)
        self.assertNotIn(("journal", "loader_probe_miss"), operations)
        sync = operations.index(("sync",))
        misses = operations.index(("journal", "loader_probe_misses"))
        first_e3 = next(
            index
            for index, operation in enumerate(operations)
            if operation[0] == "wire" and operation[1][0] == 0xE3
        )
        self.assertLess(sync, misses)
        self.assertLess(misses, first_e3)

    def test_exact_plan_passes_mandatory_offline_whole_image_qualification(self):
        result = qualify_flash_preparation(self.preparation)
        self.assertTrue(result.successful)
        self.assertTrue(result.memory_verified)

    def test_e8_and_e5_are_classified_and_bounded(self):
        transport = SimulatedLoaderTransport(
            faults=SimulatedLoaderFaults(
                checksum_failures={0: 1},
                write_failures={0: 1},
            )
        )
        result = execute_live_loader_plan(
            transport,
            self.preparation,
            interlocks=self.safety,
            policy=LiveLoaderPolicy(max_block_transmissions=3, retry_delay=0),
        )
        self.assertTrue(result.successful)
        self.assertEqual(result.write_failure_events, 1)
        self.assertTrue(result.anomalies)
        self.assertEqual(
            [item.outcome for item in result.block_receipts[0].attempt_receipts],
            [
                LoaderAttemptOutcome.CHECKSUM_REJECTED,
                LoaderAttemptOutcome.WRITE_VERIFICATION_FAILED,
                LoaderAttemptOutcome.ACKNOWLEDGED,
            ],
        )

    def test_block_retry_delay_remains_separate_from_identify_pacing(self):
        transport = SimulatedLoaderTransport(
            faults=SimulatedLoaderFaults(checksum_failures={0: 1})
        )
        with mock.patch("openmaxfire.flashing.time.sleep") as sleep:
            result = execute_live_loader_plan(
                transport,
                self.preparation,
                interlocks=self.safety,
                policy=LiveLoaderPolicy(
                    identify_retry_delay=0.0,
                    retry_delay=0.031,
                ),
            )
        self.assertTrue(result.successful)
        sleep.assert_called_once_with(0.031)

    def test_exhaustion_never_transmits_bixcheck_terminal_unread_frame(self):
        transport = SimulatedLoaderTransport(
            faults=SimulatedLoaderFaults(write_failures={0: 99})
        )
        result = execute_live_loader_plan(
            transport,
            self.preparation,
            interlocks=self.safety,
            policy=LiveLoaderPolicy(max_block_transmissions=4, retry_delay=0),
        )
        self.assertFalse(result.successful)
        self.assertEqual(result.blocks_completed, 0)
        self.assertEqual(len(result.block_receipts[0].attempt_receipts), 2)
        self.assertEqual(len(transport.writes), 3)  # EA plus exactly two E3 frames
        self.assertNotIn(b"\xED", transport.writes)

    def test_second_e5_anywhere_in_session_aborts_without_another_retry(self):
        first_address = self.preparation.loader_plan.blocks[0].word_address
        second_address = self.preparation.loader_plan.blocks[1].word_address
        transport = SimulatedLoaderTransport(
            faults=SimulatedLoaderFaults(
                write_failures={first_address: 1, second_address: 1}
            )
        )
        result = execute_live_loader_plan(
            transport,
            self.preparation,
            interlocks=self.safety,
            policy=LiveLoaderPolicy(retry_delay=0),
        )
        self.assertFalse(result.successful)
        self.assertTrue(result.recovery_required)
        self.assertEqual(result.write_failure_events, 2)
        self.assertEqual(result.blocks_completed, 1)
        self.assertEqual(result.block_receipts[1].attempts, 1)
        self.assertNotIn(b"\xED", transport.writes)

    def test_post_e7_timeout_gets_one_idempotent_retry(self):
        transport = SimulatedLoaderTransport()
        original_program_block = transport._program_block
        dropped = False

        def drop_first_e4(frame):
            nonlocal dropped
            original_program_block(frame)
            if not dropped and transport.incoming.endswith(b"\xE7\xE4"):
                transport.incoming.pop()
                dropped = True

        with mock.patch.object(
            transport, "_program_block", side_effect=drop_first_e4
        ):
            result = execute_live_loader_plan(
                transport,
                self.preparation,
                interlocks=self.safety,
                policy=LiveLoaderPolicy(retry_delay=0),
            )
        self.assertTrue(result.successful)
        outcomes = [
            item.outcome for item in result.block_receipts[0].attempt_receipts
        ]
        self.assertEqual(
            outcomes,
            [
                LoaderAttemptOutcome.POST_ACCEPT_TIMEOUT,
                LoaderAttemptOutcome.ACKNOWLEDGED,
            ],
        )

    def test_delayed_e4_is_accepted_only_after_observed_e7(self):
        transport = SimulatedLoaderTransport()
        original_read = transport.read
        delayed = False

        def delay_first_e4(size=1):
            nonlocal delayed
            if transport.incoming == bytearray(b"\xE4") and not delayed:
                delayed = True
                return b""
            return original_read(size)

        with mock.patch.object(transport, "read", side_effect=delay_first_e4):
            result = execute_live_loader_plan(
                transport,
                self.preparation,
                interlocks=self.safety,
                policy=LiveLoaderPolicy(retry_delay=0),
            )
        self.assertTrue(result.successful)
        self.assertEqual(transport.writes.count(self.preparation.loader_plan.blocks[0].frame), 1)
        self.assertEqual(
            result.block_receipts[0].attempt_receipts[0].outcome,
            LoaderAttemptOutcome.ACKNOWLEDGED,
        )

    def test_stray_late_e4_after_e5_cannot_forge_success(self):
        transport = SimulatedLoaderTransport()
        original_program_block = transport._program_block
        injected = False

        def inject_e5_then_stray_e4(frame):
            nonlocal injected
            if not injected:
                injected = True
                transport.incoming.extend(b"\xE7\xE5\xE4")
                return
            original_program_block(frame)

        with mock.patch.object(
            transport, "_program_block", side_effect=inject_e5_then_stray_e4
        ):
            result = execute_live_loader_plan(
                transport,
                self.preparation,
                interlocks=self.safety,
                policy=LiveLoaderPolicy(retry_delay=0),
            )
        self.assertFalse(result.successful)
        self.assertEqual(result.blocks_completed, 0)
        self.assertEqual(result.failure_outcome, LoaderAttemptOutcome.UNEXPECTED_RESPONSE)
        self.assertEqual(transport.writes.count(self.preparation.loader_plan.blocks[0].frame), 1)

    def test_retry_drain_transport_error_aborts_without_resending(self):
        transport = SimulatedLoaderTransport()
        original_program_block = transport._program_block
        original_read_available = transport.read_available
        awaiting_retry = False

        def drop_until_retry(frame):
            nonlocal awaiting_retry
            if not awaiting_retry:
                awaiting_retry = True
                return
            original_program_block(frame)

        def fail_retry_drain():
            if awaiting_retry:
                raise OSError("simulated in-waiting failure")
            return original_read_available()

        with mock.patch.object(
            transport, "_program_block", side_effect=drop_until_retry
        ), mock.patch.object(
            transport, "read_available", side_effect=fail_retry_drain
        ):
            result = execute_live_loader_plan(
                transport,
                self.preparation,
                interlocks=self.safety,
                policy=LiveLoaderPolicy(retry_delay=0),
            )
        self.assertFalse(result.successful)
        self.assertEqual(result.failure_outcome, LoaderAttemptOutcome.TRANSPORT_ERROR)
        self.assertEqual(transport.writes.count(self.preparation.loader_plan.blocks[0].frame), 1)

    def test_pre_e7_timeout_is_distinct_and_bounded(self):
        transport = SimulatedLoaderTransport()
        original_program_block = transport._program_block
        dropped = False

        def drop_first_frame(frame):
            nonlocal dropped
            if not dropped:
                dropped = True
                return
            original_program_block(frame)

        with mock.patch.object(
            transport, "_program_block", side_effect=drop_first_frame
        ):
            result = execute_live_loader_plan(
                transport,
                self.preparation,
                interlocks=self.safety,
                policy=LiveLoaderPolicy(retry_delay=0),
            )
        self.assertTrue(result.successful)
        self.assertEqual(
            result.block_receipts[0].attempt_receipts[0].outcome,
            LoaderAttemptOutcome.PRE_ACCEPT_TIMEOUT,
        )

    def test_unexpected_byte_aborts_without_blind_retry(self):
        first_address = self.preparation.loader_plan.blocks[0].word_address
        transport = SimulatedLoaderTransport(
            faults=SimulatedLoaderFaults(block_failures={first_address: 1})
        )
        result = execute_live_loader_plan(
            transport,
            self.preparation,
            interlocks=self.safety,
            policy=LiveLoaderPolicy(retry_delay=0),
        )
        self.assertFalse(result.successful)
        self.assertEqual(result.failure_outcome, LoaderAttemptOutcome.UNEXPECTED_RESPONSE)
        self.assertEqual(result.block_receipts[0].attempts, 1)

    def test_diagnostic_sink_failure_after_first_e3_does_not_interrupt_programming(self):
        class FailedAuditAfterProgrammingStarts:
            buffered = True

            def __init__(self):
                self.e3_intents = 0

            def record(self, direction, data):
                if direction == "tx" and bytes(data).startswith(b"\xE3"):
                    self.e3_intents += 1
                if self.e3_intents > 1:
                    raise OSError("simulated full disk")

            def sync_durable(self):
                if self.e3_intents > 1:
                    raise OSError("simulated full disk")

        class FailedJournal:
            def record(self, *args, **kwargs):
                raise OSError("simulated full disk")

        def broken_progress(*args):
            raise BrokenPipeError("simulated closed output")

        result = execute_live_loader_plan(
            SimulatedLoaderTransport(),
            self.preparation,
            interlocks=self.safety,
            policy=LiveLoaderPolicy(retry_delay=0),
            audit=FailedAuditAfterProgrammingStarts(),
            journal=FailedJournal(),
            progress=broken_progress,
        )
        self.assertTrue(result.successful)
        self.assertFalse(result.to_dict()["diagnostics_complete"])
        self.assertTrue(
            any("full disk" in item for item in result.diagnostic_errors)
        )

    def test_non_9600_loader_transport_is_blocked_before_transmission(self):
        transport = SimulatedLoaderTransport()
        transport.settings = SimpleNamespace(baudrate=19200)
        with self.assertRaises(SafetyInterlockError):
            execute_live_loader_plan(
                transport,
                self.preparation,
                interlocks=self.safety,
                policy=LiveLoaderPolicy(retry_delay=0),
            )
        self.assertEqual(transport.writes, [])
        self.assertEqual(LOADER_BAUDRATE, 9600)

    def test_entry_uses_timeout_shorter_than_loader_boot_window(self):
        transport = SimulatedLoaderTransport()
        timeouts = []
        transport.set_timeout = timeouts.append
        result = execute_live_loader_plan(
            transport,
            self.preparation,
            interlocks=self.safety,
            policy=LiveLoaderPolicy(retry_delay=0),
        )
        self.assertTrue(result.successful)
        self.assertEqual(timeouts, [0.020, 0.50])
        self.assertLess(timeouts[0], LOADER_BOOT_WINDOW_ESTIMATE_SECONDS)

    def test_late_buffered_identify_response_is_not_discarded(self):
        transport = SimulatedLoaderTransport()
        original_write = transport.write
        original_read = transport.read
        late_response_pending = False

        def schedule_late_identify(data):
            nonlocal late_response_pending
            if data == b"\xEA" and not transport.identified:
                transport.writes.append(bytes(data))
                transport.identified = True
                late_response_pending = True
                return
            original_write(data)

        def delay_identify(size=1):
            nonlocal late_response_pending
            if late_response_pending:
                late_response_pending = False
                transport.incoming.extend(b"\xEB")
                return b""
            return original_read(size)

        def read_late_available():
            data = bytes(transport.incoming)
            transport.incoming.clear()
            return data

        with mock.patch.object(
            transport, "write", side_effect=schedule_late_identify
        ), mock.patch.object(
            transport, "read", side_effect=delay_identify
        ), mock.patch.object(
            transport, "read_available", side_effect=read_late_available
        ):
            result = execute_live_loader_plan(
                transport,
                self.preparation,
                interlocks=self.safety,
                policy=LiveLoaderPolicy(retry_delay=0),
            )
        self.assertTrue(result.successful)
        self.assertEqual(transport.writes.count(b"\xEA"), 1)

    def test_failed_checksum_still_preserves_complete_preflight_backup(self):
        raw = bytearray(default_eeprom(PROFILES_BY_KEY["fw202-format04"]))
        raw[0x40] ^= 1
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "eeprom-before.json"
            client = MaxFireClient(
                SimulatedTransport(
                    SimulatedController("fw202-format04", eeprom=raw)
                )
            )
            try:
                with self.assertRaises(VerificationError):
                    prepare_live_flash(
                        client,
                        self.image,
                        port="SIM0",
                        current_baudrate=9600,
                        interlocks=self.safety,
                        request_delay=0,
                        backup_path=path,
                    )
            finally:
                client.close()
            backup = json.loads(path.read_text())
            self.assertFalse(backup["checksum"]["matches"])
            self.assertEqual(len(bytes.fromhex(backup["raw_hex"])), 0x100)

    def test_forged_or_truncated_wire_plan_is_rejected_before_transmission(self):
        forged_plan = replace(
            self.preparation.loader_plan,
            blocks=self.preparation.loader_plan.blocks[:-1],
        )
        forged = replace(self.preparation, loader_plan=forged_plan)
        transport = SimulatedLoaderTransport()
        with self.assertRaises(VerificationError):
            execute_live_loader_plan(
                transport,
                forged,
                interlocks=self.safety,
                policy=LiveLoaderPolicy(retry_delay=0),
            )
        self.assertEqual(transport.writes, [])

    def test_missing_ed_ack_can_recover_only_after_all_blocks_verified(self):
        transport = SimulatedLoaderTransport(
            faults=SimulatedLoaderFaults(completion_failures=1)
        )
        result = execute_live_loader_plan(
            transport,
            self.preparation,
            interlocks=self.safety,
            policy=LiveLoaderPolicy(retry_delay=0),
        )
        self.assertFalse(result.successful)
        self.assertTrue(result.pic_side_blocks_verified)
        self.assertFalse(result.completion_acknowledged)
        recovered = recover_live_loader_completion(transport, result)
        self.assertTrue(recovered)
        self.assertTrue(transport.application_running)

    def test_completion_recovery_rejects_physical_and_simulator_subclass(self):
        transport = SimulatedLoaderTransport(
            faults=SimulatedLoaderFaults(completion_failures=1)
        )
        result = execute_live_loader_plan(
            transport,
            self.preparation,
            interlocks=self.safety,
            policy=LiveLoaderPolicy(retry_delay=0),
        )

        class PhysicalTransport:
            simulation_only = True

            def __init__(self):
                self.writes = []

            def write(self, data):
                self.writes.append(bytes(data))

            def read(self, size=1):
                return b""

            def close(self):
                return None

        class SimulatorSubclass(SimulatedLoaderTransport):
            pass

        for candidate in (PhysicalTransport(), SimulatorSubclass()):
            with self.subTest(candidate=type(candidate).__name__):
                with self.assertRaises(SafetyInterlockError):
                    recover_live_loader_completion(candidate, result)
                self.assertEqual(candidate.writes, [])

    def test_postflash_requires_target_identity_and_unchanged_eeprom(self):
        raw = bytes(self.preparation.eeprom_before[address] for address in range(0x100))
        client = MaxFireClient(
            SimulatedTransport(SimulatedController("fw206-format05", eeprom=raw))
        )
        try:
            verification, after, _ = verify_post_flash(
                client, self.preparation, request_delay=0
            )
        finally:
            client.close()
        self.assertEqual(bytes(after.values()), raw)
        self.assertTrue(verification.programming_verified)
        self.assertTrue(verification.calibration_required)
        self.assertFalse(verification.ready_for_operation)

        changed = bytearray(raw)
        changed[0x40] ^= 1
        client = MaxFireClient(
            SimulatedTransport(
                SimulatedController("fw206-format05", eeprom=changed)
            )
        )
        try:
            with self.assertRaises(VerificationError) as raised:
                verify_post_flash(client, self.preparation, request_delay=0)
        finally:
            client.close()
        self.assertIn("A40", str(raised.exception))

    def test_recovery_preparation_uses_prior_backup_without_running_application(self):
        with self.assertRaises(SafetyInterlockError):
            prepare_recovery_flash(
                self.image,
                self.preparation.eeprom_backup,
                port="SIM0",
                current_baudrate=9600,
                interlocks=self.safety,
            )
        recovery_safety = safe_interlocks(recovery_target_matches_backup=True)
        recovery = prepare_recovery_flash(
            self.image,
            self.preparation.eeprom_backup,
            port="SIM0",
            current_baudrate=9600,
            interlocks=recovery_safety,
        )
        self.assertTrue(recovery.recovery_mode)
        transport = SimulatedLoaderTransport()
        result = execute_live_loader_plan(
            transport,
            recovery,
            interlocks=recovery_safety,
            policy=LiveLoaderPolicy(retry_delay=0),
        )
        self.assertTrue(result.successful)

    def test_flash_journal_is_append_only_and_machine_readable(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "journal.jsonl"
            journal = FlashJournal(path, metadata={"image_sha256": self.image.sha256})
            journal.record(
                "block",
                index=1,
                outcome="acknowledged",
                schema="forged-schema",
                sequence=999,
            )
            journal.close()
            events = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual([item["event"] for item in events], ["session", "block"])
            self.assertEqual([item["sequence"] for item in events], [1, 2])
            self.assertEqual(
                {item["schema"] for item in events},
                {"openmaxfire.flash-journal.v1"},
            )
            with self.assertRaises(FileExistsError):
                FlashJournal(path, metadata={})

    def test_session_marker_precedes_programming_and_clears_only_when_verified(self):
        with tempfile.TemporaryDirectory() as directory:
            session = Path(directory) / "session"
            session.mkdir()
            state = FlashSessionState(session, metadata={"image_sha256": self.image.sha256})
            marker = session / "RECOVERY_REQUIRED.txt"
            self.assertFalse(marker.exists())
            state.transition(
                FlashSessionStatus.PROGRAMMING,
                message="armed",
                recovery_required=True,
            )
            self.assertTrue(marker.is_file())
            self.assertIn("block zero", marker.read_text())
            state.transition(
                FlashSessionStatus.COMPLETE,
                message="verified",
                recovery_required=False,
            )
            self.assertFalse(marker.exists())
            document = json.loads((session / "state.json").read_text())
            self.assertEqual(document["status"], "complete_verified")

    def test_recovery_bundle_carries_and_authenticates_exact_hex(self):
        with tempfile.TemporaryDirectory() as directory:
            session = Path(directory) / "session"
            session.mkdir()
            preparation = self.preparation.to_dict()
            save_json_document(preparation, session / "preparation.json")
            save_json_document(
                self.preparation.eeprom_backup,
                session / "eeprom-before.json",
            )
            preserve_recovery_bundle(
                FW206,
                self.image,
                preparation,
                session_dir=session,
            )
            state = FlashSessionState(
                session, metadata={"image_sha256": self.image.sha256}
            )
            state.transition(
                FlashSessionStatus.RECOVERY_REQUIRED,
                message="simulated interrupted session",
                recovery_required=True,
            )
            image, rebuilt, backup, manifest = load_recovery_bundle(session)
            self.assertEqual(image.sha256, self.image.sha256)
            self.assertEqual(rebuilt["eeprom_before_sha256"], preparation["eeprom_before_sha256"])
            self.assertEqual(backup["raw_hex"], self.preparation.eeprom_backup["raw_hex"])
            self.assertEqual(manifest["firmware_filename"], FW206.name)

            rescue_image = session / "rescue" / FW206.name
            raw = bytearray(rescue_image.read_bytes())
            raw[10] ^= 1
            rescue_image.write_bytes(raw)
            with self.assertRaises(VerificationError):
                load_recovery_bundle(session)

    def test_recovery_bundle_accepts_pre_v011_identity_document(self):
        with tempfile.TemporaryDirectory() as directory:
            session = Path(directory) / "session"
            session.mkdir()
            preparation = self.preparation.to_dict()
            save_json_document(preparation, session / "preparation.json")
            save_json_document(
                self.preparation.eeprom_backup,
                session / "eeprom-before.json",
            )
            preserve_recovery_bundle(
                FW206,
                self.image,
                preparation,
                session_dir=session,
            )

            preparation_path = session / "preparation.json"
            legacy = json.loads(preparation_path.read_text())
            legacy["current_identity"].pop("support")
            preparation_path.unlink()
            save_json_document(legacy, preparation_path)

            manifest_path = session / "rescue" / "recovery-manifest.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["preparation_sha256"] = hashlib.sha256(
                preparation_path.read_bytes()
            ).hexdigest()
            manifest_path.unlink()
            save_json_document(manifest, manifest_path)

            state = FlashSessionState(
                session, metadata={"image_sha256": self.image.sha256}
            )
            state.transition(
                FlashSessionStatus.RECOVERY_REQUIRED,
                message="simulated legacy interrupted session",
                recovery_required=True,
            )
            _, rebuilt, _, _ = load_recovery_bundle(session)
            self.assertNotIn("support", rebuilt["current_identity"])

    def test_recovery_bundle_requires_unresolved_marker_and_delegates_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            successor = root / "successor"
            source.mkdir()
            successor.mkdir()
            preparation = self.preparation.to_dict()
            for target in (source, successor):
                save_json_document(preparation, target / "preparation.json")
                save_json_document(
                    self.preparation.eeprom_backup,
                    target / "eeprom-before.json",
                )
                preserve_recovery_bundle(
                    FW206,
                    self.image,
                    preparation,
                    session_dir=target,
                )
            with self.assertRaises(VerificationError):
                load_recovery_bundle(source)

            source_state = FlashSessionState(
                source, metadata={"image_sha256": self.image.sha256}
            )
            source_state.transition(
                FlashSessionStatus.RECOVERY_REQUIRED,
                message="source requires recovery",
                recovery_required=True,
            )
            successor_state = FlashSessionState(
                successor, metadata={"image_sha256": self.image.sha256}
            )
            successor_state.transition(
                FlashSessionStatus.RECOVERY_REQUIRED,
                message="successor owns recovery",
                recovery_required=True,
            )
            delegation = delegate_recovery_source(
                source,
                successor,
                image_sha256=self.image.sha256,
            )
            self.assertEqual(delegation["recovery_session"], "successor")
            self.assertNotIn(str(root), json.dumps(delegation))
            self.assertFalse((source / "RECOVERY_REQUIRED.txt").exists())
            self.assertTrue((source / "RECOVERY_DELEGATED_TO.json").is_file())
            with self.assertRaises(VerificationError) as raised:
                load_recovery_bundle(source)
            self.assertIn("successor", str(raised.exception))

    def test_recovery_delegation_authenticates_successor_before_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            successor = Path(directory) / "successor"
            source.mkdir()
            successor.mkdir()
            source_state = FlashSessionState(
                source, metadata={"image_sha256": self.image.sha256}
            )
            source_state.transition(
                FlashSessionStatus.RECOVERY_REQUIRED,
                message="source requires recovery",
                recovery_required=True,
            )

            with self.assertRaises(VerificationError):
                delegate_recovery_source(
                    source,
                    successor,
                    image_sha256=self.image.sha256,
                )
            self.assertTrue((source / "RECOVERY_REQUIRED.txt").is_file())
            self.assertFalse((source / "RECOVERY_DELEGATED_TO.json").exists())

            with self.assertRaises(VerificationError):
                delegate_recovery_source(
                    source,
                    source,
                    image_sha256=self.image.sha256,
                )
            self.assertTrue((source / "RECOVERY_REQUIRED.txt").is_file())


class FlashCliPlanTests(unittest.TestCase):
    def test_plan_only_authenticates_image_and_never_opens_serial(self):
        from openmaxfire.cli import main

        output = io.StringIO()
        with mock.patch("openmaxfire.cli.SerialTransport", side_effect=AssertionError):
            with contextlib.redirect_stdout(output):
                result = main(
                    [
                        "flash",
                        str(FW270),
                        "--plan-only",
                        "--current-profile",
                        "fw206-format05",
                        "--json",
                    ]
                )
        self.assertEqual(result, 0)
        document = json.loads(output.getvalue())
        self.assertEqual(document["schema"], "openmaxfire.live-flash-plan.v2")
        self.assertEqual(document["approved_firmware"]["loader_baudrate"], 9600)
        self.assertEqual(document["approved_firmware"]["application_baudrate"], 19200)
        self.assertTrue(document["data_format_migration_required"])
        self.assertFalse(document["physical_e3_enabled"])
        self.assertEqual(document["execution_mode"], "offline_authenticated_plan")
        self.assertNotIn("manual_power_cycle_required", document)
        self.assertNotIn("software_reset_used", document)
        loader_plan = document["loader_plan"]
        self.assertEqual(loader_plan["schema"], "openmaxfire.loader-plan.v3")
        self.assertTrue(loader_plan["authenticated_simulator_plan"])
        self.assertFalse(loader_plan["physical_e3_enabled"])
        self.assertNotIn("live_executable", loader_plan)
        self.assertIn("authorizes no physical", loader_plan["safety_boundary"])


if __name__ == "__main__":
    unittest.main()
