import hashlib
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from openmaxfire.audit import AuditTrail
from openmaxfire.client import MaxFireClient
from openmaxfire.errors import SafetyInterlockError, VerificationError
from openmaxfire.firmware import FirmwareImage
from openmaxfire.flashing import (
    MANUAL_RESET_FIXTURE,
    FlashJournal,
    FlashSessionState,
    FlashSessionStatus,
    FlashSafetyInterlocks,
    LiveLoaderPolicy,
    ManualResetQualification,
    build_manual_reset_qualification,
    execute_loader_rehearsal,
    execute_manual_reset_live_loader_plan,
    execute_manual_reset_loader_rehearsal,
    prepare_live_flash,
)
from openmaxfire.manual_flash import (
    ManualFlashSettings,
    run_manual_reset_flash,
    run_manual_reset_rehearsals,
)
from openmaxfire.simulator import (
    SimulatedController,
    SimulatedFlashSessionTransport,
    SimulatedLoaderTransport,
    SimulatedTransport,
)
from openmaxfire.transport import SerialSettings, SerialTransport


ROOT = Path(__file__).resolve().parents[1]
FW206 = ROOT / "reverse-engineering/firmware/2.06/extracted/Bixby_02060021_Downloader.hex"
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
    }
    values.update(overrides)
    return FlashSafetyInterlocks(**values)


class _SerialDeviceAdapter:
    """Expose a full-session simulator through pyserial's small surface."""

    def __init__(self, session):
        self.session = session
        self.timeout = getattr(getattr(session, "settings", None), "timeout", 0.01)
        self._baudrate = getattr(
            getattr(session, "settings", None), "baudrate", 9600
        )
        self.break_condition = False
        self.closed = False

    @property
    def baudrate(self):
        return self._baudrate

    @baudrate.setter
    def baudrate(self, value):
        self._baudrate = value
        setter = getattr(self.session, "set_baudrate", None)
        if setter is not None:
            setter(value)

    @property
    def in_waiting(self):
        return len(self.session.incoming)

    def write(self, data):
        self.session.write(data)
        return len(data)

    def flush(self):
        return None

    def read(self, size=1):
        return self.session.read(size)

    def close(self):
        self.closed = True
        self.session.close()


def exact_serial_transport(session, *, port="SIM0", baudrate=9600):
    transport = object.__new__(SerialTransport)
    transport.settings = SerialSettings(
        port,
        baudrate,
        0.01,
        exclusive=True,
        dtr=False,
        rts=False,
    )
    transport._serial = _SerialDeviceAdapter(session)
    return transport


class _FakeSleepInhibitor:
    backend = "test"

    def __enter__(self):
        return self

    def ensure_active(self):
        return None

    def __exit__(self, exc_type, exc, traceback):
        return None


class ManualResetFlashingTests(unittest.TestCase):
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

    def _qualification(self, cycles=1):
        hashes = tuple(f"{index:064x}" for index in range(1, cycles + 1))
        return build_manual_reset_qualification(
            self.preparation,
            cable_id="P0-001",
            evidence_sha256s=hashes,
        )

    def test_manual_rehearsal_accepts_exact_serial_and_can_only_send_ea_ed(self):
        session = SimulatedLoaderTransport()
        transport = exact_serial_transport(session)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            audit = AuditTrail(
                root / "traffic.jsonl", durable=True, buffered=True
            )
            journal = FlashJournal(root / "journal.jsonl", metadata={})
            try:
                result = execute_manual_reset_loader_rehearsal(
                    transport,
                    self.preparation,
                    interlocks=self.safety,
                    policy=LiveLoaderPolicy(retry_delay=0),
                    audit=audit,
                    journal=journal,
                )
            finally:
                audit.close()
                journal.close()
        self.assertTrue(result.successful)
        self.assertEqual(session.writes, [b"\xEA", b"\xED"])
        self.assertFalse(any(item.startswith(b"\xE3") for item in session.writes))

    def test_manual_rehearsal_requires_a_fresh_ea_before_accepting_buffered_eb(self):
        session = SimulatedLoaderTransport()
        session.incoming.extend(b"\xEB")
        transport = exact_serial_transport(session)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            audit = AuditTrail(
                root / "traffic.jsonl", durable=True, buffered=True
            )
            journal = FlashJournal(root / "journal.jsonl", metadata={})
            try:
                result = execute_manual_reset_loader_rehearsal(
                    transport,
                    self.preparation,
                    interlocks=self.safety,
                    policy=LiveLoaderPolicy(retry_delay=0),
                    audit=audit,
                    journal=journal,
                )
            finally:
                audit.close()
                journal.close()
        self.assertTrue(result.successful)
        self.assertEqual(session.writes, [b"\xEA", b"\xED"])

    def test_generic_rehearsal_still_rejects_exact_physical_transport(self):
        session = SimulatedLoaderTransport()
        transport = exact_serial_transport(session)
        with self.assertRaisesRegex(SafetyInterlockError, "physical loader traffic"):
            execute_loader_rehearsal(
                transport,
                self.preparation,
                interlocks=self.safety,
            )
        self.assertEqual(session.writes, [])

    def test_programming_rejects_zero_cycles_before_loader_traffic(self):
        session = SimulatedLoaderTransport()
        transport = exact_serial_transport(session)
        qualification = self._qualification(cycles=0)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            qualification_path = root / "qualification.json"
            qualification_path.write_text(
                json.dumps(qualification.to_dict(), indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            audit = AuditTrail(root / "traffic.jsonl", durable=True, buffered=True)
            journal = FlashJournal(root / "journal.jsonl", metadata={})
            state = FlashSessionState(
                root,
                metadata={
                    "fixture": MANUAL_RESET_FIXTURE,
                    "cable_id": "P0-001",
                    "image_sha256": self.image.sha256,
                    "reset": "manual",
                    "dtr": False,
                    "rts": False,
                    "uart_break": False,
                },
            )
            state.transition(
                FlashSessionStatus.PROGRAMMING,
                message="test",
                recovery_required=True,
            )
            try:
                with self.assertRaisesRegex(SafetyInterlockError, "at least one clean"):
                    execute_manual_reset_live_loader_plan(
                        transport,
                        self.preparation,
                        cable_id="P0-001",
                        qualification_path=qualification_path,
                        session_state=state,
                        interlocks=self.safety,
                        confirm_release=lambda _instruction, _expected: True,
                        audit=audit,
                        journal=journal,
                    )
            finally:
                audit.close()
                journal.close()
        self.assertEqual(session.writes, [])

    def test_programming_requires_recovery_marker_before_first_e3(self):
        session = SimulatedLoaderTransport()
        transport = exact_serial_transport(session)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            qualification_path = self._write_qualification_corpus(
                root / "qualified"
            )
            audit = AuditTrail(root / "traffic.jsonl", durable=True, buffered=True)
            journal = FlashJournal(root / "journal.jsonl", metadata={})
            state = FlashSessionState(
                root,
                metadata={
                    "fixture": MANUAL_RESET_FIXTURE,
                    "cable_id": "P0-001",
                    "image_sha256": self.image.sha256,
                    "reset": "manual",
                    "dtr": False,
                    "rts": False,
                    "uart_break": False,
                },
            )
            try:
                with self.assertRaisesRegex(SafetyInterlockError, "PROGRAMMING state"):
                    execute_manual_reset_live_loader_plan(
                        transport,
                        self.preparation,
                        cable_id="P0-001",
                        qualification_path=qualification_path,
                        session_state=state,
                        interlocks=self.safety,
                        confirm_release=lambda _instruction, _expected: True,
                        audit=audit,
                        journal=journal,
                    )
            finally:
                audit.close()
                journal.close()
        self.assertEqual(session.writes, [])

    def test_programming_rejects_in_memory_qualification_without_raw_corpus(self):
        session = SimulatedLoaderTransport()
        transport = exact_serial_transport(session)
        qualification = self._qualification()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            qualification_path = root / "qualification.json"
            qualification_path.write_text(
                json.dumps(qualification.to_dict(), indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            audit = AuditTrail(root / "traffic.jsonl", durable=True, buffered=True)
            journal = FlashJournal(root / "journal.jsonl", metadata={})
            state = FlashSessionState(
                root,
                metadata={
                    "fixture": MANUAL_RESET_FIXTURE,
                    "cable_id": "P0-001",
                    "image_sha256": self.image.sha256,
                    "reset": "manual",
                    "dtr": False,
                    "rts": False,
                    "uart_break": False,
                },
            )
            state.transition(
                FlashSessionStatus.PROGRAMMING,
                message="test",
                recovery_required=True,
            )
            try:
                with self.assertRaisesRegex(VerificationError, "cycle 1"):
                    execute_manual_reset_live_loader_plan(
                        transport,
                        self.preparation,
                        cable_id="P0-001",
                        qualification_path=qualification_path,
                        session_state=state,
                        interlocks=self.safety,
                        confirm_release=lambda _instruction, _expected: True,
                        audit=audit,
                        journal=journal,
                    )
            finally:
                audit.close()
                journal.close()
        self.assertEqual(session.writes, [])

    def test_qualification_requires_every_recorded_cycle_to_pass(self):
        pair = self._qualification(cycles=2)
        self.assertTrue(pair.qualified_for_e3)
        for changes in (
            {"consecutive_successes": 1},
            {"flash_write_commands_sent": 1},
            {"unexpected_tx_events": 1},
            {"anomalies": ("failed return",)},
        ):
            with self.subTest(changes=changes):
                self.assertFalse(replace(pair, **changes).qualified_for_e3)

    def test_one_cycle_runner_creates_verified_zero_write_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            simulated = SimulatedFlashSessionTransport(
                "fw202-format04", "fw206-format05"
            )
            physical = exact_serial_transport(simulated)

            def transport_factory(_settings):
                return physical

            outcome = run_manual_reset_rehearsals(
                FW206,
                ManualFlashSettings(
                    port="SIM0",
                    current_baudrate=9600,
                    cable_id="P0-001",
                    session_dir=root / "run",
                    interlocks=self.safety,
                    timeout=0.01,
                    request_delay=0,
                    handoff_delay=0,
                    application_ready_timeout=0.1,
                    loader_policy=LiveLoaderPolicy(retry_delay=0),
                ),
                cycles=1,
                confirm=lambda _instruction, expected: expected == "ARM REHEARSAL 1",
                write_console=lambda _message, _error: None,
                transport_factory=transport_factory,
            )
            document = json.loads(
                (root / "run/qualification.json").read_text(encoding="utf-8")
            )
            cycle = json.loads(
                (root / "run/cycles/cycle-001.json").read_text(encoding="utf-8")
            )
        self.assertTrue(outcome.successful)
        self.assertTrue(outcome.qualification.qualified_for_e3)
        self.assertTrue(document["qualified_for_e3"])
        self.assertEqual(document["minimum_consecutive_successes"], 1)
        self.assertFalse(document["production_release_qualified"])
        self.assertEqual(cycle["loader_tx_payloads"], ["EA", "ED"])
        self.assertEqual(cycle["flash_write_commands_sent"], 0)

    def _write_qualification_corpus(self, root, *, cycles=1):
        image = self.image
        preparation = self.preparation
        cycles_dir = root / "cycles"
        cycles_dir.mkdir(parents=True)
        hashes = []
        for cycle in range(1, cycles + 1):
            traffic = cycles_dir / f"loader-{cycle:03d}.jsonl"
            audit_documents = [
                {
                    "schema": "openmaxfire.serial-audit.v1",
                    "event": "session",
                    "metadata": {
                        "phase": "manual-reset-zero-write-rehearsal",
                        "cycle": cycle,
                        "fixture": MANUAL_RESET_FIXTURE,
                        "cable_id": "P0-001",
                        "program_blocks_allowed": False,
                        "manual_reset": True,
                    },
                },
                {
                    "schema": "openmaxfire.serial-audit.v1",
                    "event": "traffic",
                    "sequence": 1,
                    "direction": "tx",
                    "byte_count": 1,
                    "data_hex": "EA",
                },
                {
                    "schema": "openmaxfire.serial-audit.v1",
                    "event": "traffic",
                    "sequence": 2,
                    "direction": "rx",
                    "byte_count": 1,
                    "data_hex": "EB",
                },
                {
                    "schema": "openmaxfire.serial-audit.v1",
                    "event": "traffic",
                    "sequence": 3,
                    "direction": "tx",
                    "byte_count": 1,
                    "data_hex": "ED",
                },
                {
                    "schema": "openmaxfire.serial-audit.v1",
                    "event": "traffic",
                    "sequence": 4,
                    "direction": "rx",
                    "byte_count": 1,
                    "data_hex": "E4",
                },
            ]
            traffic.write_text(
                "".join(json.dumps(item, sort_keys=True) + "\n" for item in audit_documents),
                encoding="utf-8",
            )
            traffic_sha = hashlib.sha256(traffic.read_bytes()).hexdigest()
            document = {
                "schema": "openmaxfire.manual-reset-rehearsal-cycle.v1",
                "cycle": cycle,
                "fixture": MANUAL_RESET_FIXTURE,
                "cable_id": "P0-001",
                "image_sha256": image.sha256,
                "successful": True,
                "loader": {
                    "successful": True,
                    "flash_write_commands_sent": 0,
                    "program_blocks_sent": 0,
                },
                "application_unchanged": {
                    "successful": True,
                    "identity": preparation.current_identity.to_dict(),
                    "eeprom_sha256": hashlib.sha256(
                        bytes(preparation.eeprom_before[index] for index in range(256))
                    ).hexdigest(),
                },
                "loader_traffic_sha256": traffic_sha,
                "loader_tx_payloads": ["EA", "ED"],
                "flash_write_commands_sent": 0,
                "unexpected_tx_events": 0,
            }
            path = cycles_dir / f"cycle-{cycle:03d}.json"
            path.write_text(
                json.dumps(document, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            hashes.append(hashlib.sha256(path.read_bytes()).hexdigest())
        qualification = ManualResetQualification(
            cable_id="P0-001",
            created_utc="2026-09-10T00:00:00+00:00",
            image_sha256=image.sha256,
            current_profile_key=preparation.current_profile.key,
            controller_identity=preparation.current_identity.to_dict(),
            eeprom_sha256=hashlib.sha256(
                bytes(preparation.eeprom_before[index] for index in range(256))
            ).hexdigest(),
            total_cycles=cycles,
            consecutive_successes=cycles,
            flash_write_commands_sent=0,
            unexpected_tx_events=0,
            evidence_sha256s=tuple(hashes),
        )
        path = root / "qualification.json"
        path.write_text(
            json.dumps(qualification.to_dict(), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return path

    def test_full_runner_rehearses_then_programs_and_verifies_one_handle(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            qualification_path = self._write_qualification_corpus(root / "qualified", cycles=2)
            simulated = SimulatedFlashSessionTransport(
                "fw202-format04", "fw206-format05"
            )
            physical = exact_serial_transport(simulated)
            prompts = []

            def confirm(_instruction, expected):
                prompts.append(expected)
                return True

            outcome = run_manual_reset_flash(
                FW206,
                qualification_path,
                ManualFlashSettings(
                    port="SIM0",
                    current_baudrate=9600,
                    cable_id="P0-001",
                    session_dir=root / "flash",
                    interlocks=self.safety,
                    timeout=0.01,
                    request_delay=0,
                    handoff_delay=0,
                    application_ready_timeout=0.1,
                    loader_policy=LiveLoaderPolicy(retry_delay=0),
                ),
                confirm=confirm,
                write_console=lambda _message, _error: None,
                transport_factory=lambda _settings: physical,
                sleep_inhibitor_factory=_FakeSleepInhibitor,
            )
            state = json.loads(
                (root / "flash/state.json").read_text(encoding="utf-8")
            )
            loader_result = json.loads(
                (root / "flash/loader-result.json").read_text(encoding="utf-8")
            )
        program_frames = [item for item in simulated.writes if item.startswith(b"\xE3")]
        self.assertTrue(outcome.successful)
        self.assertEqual(outcome.qualification.total_cycles, 1)
        self.assertEqual(len(program_frames), 476)
        self.assertEqual(simulated.writes.count(b"\xED"), 2)
        self.assertEqual(prompts[0], "ARM REHEARSAL 1")
        self.assertTrue(prompts[1].startswith("FLASH 2.06 "))
        self.assertTrue(prompts[2].startswith("TARGET HELD "))
        self.assertTrue(prompts[3].startswith("ARM E3 "))
        self.assertEqual(loader_result["blocks_completed"], 476)
        self.assertEqual(state["status"], "programming_verified_calibration_required")
        self.assertFalse(state["recovery_required"])
        self.assertFalse((root / "flash/RECOVERY_REQUIRED.txt").exists())

    def test_206_to_270_uses_one_fresh_rehearsal_without_prior_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            simulated = SimulatedFlashSessionTransport(
                "fw206-format05", "fw270-format07"
            )
            physical = exact_serial_transport(simulated)
            prompts = []

            outcome = run_manual_reset_flash(
                FW270,
                settings=ManualFlashSettings(
                    port="SIM0",
                    current_baudrate=9600,
                    cable_id="P0-001",
                    session_dir=root / "flash",
                    interlocks=self.safety,
                    timeout=0.01,
                    request_delay=0,
                    handoff_delay=0,
                    application_ready_timeout=0.1,
                    loader_policy=LiveLoaderPolicy(retry_delay=0),
                ),
                confirm=lambda _instruction, expected: (
                    prompts.append(expected) or True
                ),
                write_console=lambda _message, _error: None,
                transport_factory=lambda _settings: physical,
                sleep_inhibitor_factory=_FakeSleepInhibitor,
            )
            evidence = json.loads(
                (root / "flash/qualification.json").read_text(encoding="utf-8")
            )
            self.assertEqual(evidence["total_cycles"], 1)
            self.assertEqual(evidence["consecutive_successes"], 1)
            self.assertTrue(evidence["qualified_for_e3"])
            self.assertEqual([p for p in prompts if p.startswith("ARM REHEARSAL")],
                             ["ARM REHEARSAL 1"])
            self.assertEqual(simulated.writes.count(b"\xED"), 2)
            state = json.loads(
                (root / "flash/state.json").read_text(encoding="utf-8")
            )
            loader_result = json.loads(
                (root / "flash/loader-result.json").read_text(encoding="utf-8")
            )

        program_frames = [
            item for item in simulated.writes if item.startswith(b"\xE3")
        ]
        self.assertTrue(outcome.successful)
        self.assertEqual(len(program_frames), 481)
        self.assertEqual(loader_result["blocks_completed"], 481)
        self.assertTrue(prompts[1].startswith("FLASH 2.70 "))
        self.assertEqual(simulated.settings.baudrate, 19200)
        self.assertEqual(
            state["status"], "programming_verified_calibration_required"
        )
        self.assertFalse(state["recovery_required"])

    def test_full_runner_rejects_rehashed_e3_in_rehearsal_audit_before_open(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            qualification_path = self._write_qualification_corpus(root / "qualified")
            traffic_path = root / "qualified/cycles/loader-001.jsonl"
            traffic_documents = [
                json.loads(line)
                for line in traffic_path.read_text(encoding="utf-8").splitlines()
            ]
            traffic_documents.insert(
                3,
                {
                    "schema": "openmaxfire.serial-audit.v1",
                    "event": "traffic",
                    "sequence": 3,
                    "direction": "tx",
                    "byte_count": 1,
                    "data_hex": "E3",
                },
            )
            for sequence, event in enumerate(traffic_documents[1:], start=1):
                event["sequence"] = sequence
            traffic_path.write_text(
                "".join(
                    json.dumps(item, sort_keys=True) + "\n"
                    for item in traffic_documents
                ),
                encoding="utf-8",
            )

            cycle_path = root / "qualified/cycles/cycle-001.json"
            cycle_document = json.loads(cycle_path.read_text(encoding="utf-8"))
            cycle_document["loader_traffic_sha256"] = hashlib.sha256(
                traffic_path.read_bytes()
            ).hexdigest()
            cycle_path.write_text(
                json.dumps(cycle_document, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            qualification_document = json.loads(
                qualification_path.read_text(encoding="utf-8")
            )
            qualification_document["evidence_sha256s"][0] = hashlib.sha256(
                cycle_path.read_bytes()
            ).hexdigest()
            qualification_path.write_text(
                json.dumps(qualification_document, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )

            opened = False

            def transport_factory(_settings):
                nonlocal opened
                opened = True
                raise AssertionError("serial transport must not open")

            with self.assertRaisesRegex(VerificationError, "cycle 1"):
                run_manual_reset_flash(
                    FW206,
                    qualification_path,
                    ManualFlashSettings(
                        port="SIM0",
                        current_baudrate=9600,
                        cable_id="P0-001",
                        session_dir=root / "flash",
                        interlocks=self.safety,
                    ),
                    transport_factory=transport_factory,
                )
            self.assertFalse(opened)

    def test_full_runner_rejects_rehashed_wrong_rehearsal_response_before_open(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            qualification_path = self._write_qualification_corpus(root / "qualified")
            traffic_path = root / "qualified/cycles/loader-001.jsonl"
            traffic_documents = [
                json.loads(line)
                for line in traffic_path.read_text(encoding="utf-8").splitlines()
            ]
            traffic_documents[2]["data_hex"] = "E6"
            traffic_path.write_text(
                "".join(
                    json.dumps(item, sort_keys=True) + "\n"
                    for item in traffic_documents
                ),
                encoding="utf-8",
            )

            cycle_path = root / "qualified/cycles/cycle-001.json"
            cycle_document = json.loads(cycle_path.read_text(encoding="utf-8"))
            cycle_document["loader_traffic_sha256"] = hashlib.sha256(
                traffic_path.read_bytes()
            ).hexdigest()
            cycle_path.write_text(
                json.dumps(cycle_document, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            qualification_document = json.loads(
                qualification_path.read_text(encoding="utf-8")
            )
            qualification_document["evidence_sha256s"][0] = hashlib.sha256(
                cycle_path.read_bytes()
            ).hexdigest()
            qualification_path.write_text(
                json.dumps(qualification_document, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )

            opened = False

            def transport_factory(_settings):
                nonlocal opened
                opened = True
                raise AssertionError("serial transport must not open")

            with self.assertRaisesRegex(VerificationError, "cycle 1"):
                run_manual_reset_flash(
                    FW206,
                    qualification_path,
                    ManualFlashSettings(
                        port="SIM0",
                        current_baudrate=9600,
                        cable_id="P0-001",
                        session_dir=root / "flash",
                        interlocks=self.safety,
                    ),
                    transport_factory=transport_factory,
                )
            self.assertFalse(opened)

    def test_missing_fresh_rehearsal_log_stops_programming_even_with_prior_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            prior = self._write_qualification_corpus(root / "prior")
            simulated = SimulatedFlashSessionTransport("fw202-format04", "fw206-format05")
            physical = exact_serial_transport(simulated)

            def confirm(_instruction, expected):
                if expected.startswith("FLASH "):
                    (root / "flash/cycles/loader-001.jsonl").unlink()
                return True

            with self.assertRaisesRegex(VerificationError, "cycle 1"):
                run_manual_reset_flash(
                    FW206, prior,
                    ManualFlashSettings(
                        port="SIM0", current_baudrate=9600, cable_id="P0-001",
                        session_dir=root / "flash", interlocks=self.safety,
                        timeout=0.01, request_delay=0, handoff_delay=0,
                        application_ready_timeout=0.1,
                    ),
                    confirm=confirm,
                    write_console=lambda _message, _error: None,
                    transport_factory=lambda _settings: physical,
                    sleep_inhibitor_factory=_FakeSleepInhibitor,
                )
            self.assertFalse(any(frame.startswith(b"\xE3") for frame in simulated.writes))
            self.assertFalse((root / "flash/RECOVERY_REQUIRED.txt").exists())

    def test_declining_final_release_clears_marker_without_e3(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            qualification_path = self._write_qualification_corpus(root / "qualified")
            simulated = SimulatedFlashSessionTransport(
                "fw202-format04", "fw206-format05"
            )
            physical = exact_serial_transport(simulated)

            def confirm(_instruction, expected):
                return not expected.startswith("ARM E3 ")

            with self.assertRaisesRegex(
                SafetyInterlockError, "did not release/arm"
            ):
                run_manual_reset_flash(
                    FW206,
                    qualification_path,
                    ManualFlashSettings(
                        port="SIM0",
                        current_baudrate=9600,
                        cable_id="P0-001",
                        session_dir=root / "flash",
                        interlocks=self.safety,
                        timeout=0.01,
                        request_delay=0,
                        handoff_delay=0,
                        application_ready_timeout=0.1,
                        loader_policy=LiveLoaderPolicy(retry_delay=0),
                    ),
                    confirm=confirm,
                    write_console=lambda _message, _error: None,
                    transport_factory=lambda _settings: physical,
                    sleep_inhibitor_factory=_FakeSleepInhibitor,
                )
            state = json.loads(
                (root / "flash/state.json").read_text(encoding="utf-8")
            )
            self.assertEqual(state["status"], "aborted_before_programming")
            self.assertFalse(state["recovery_required"])
            self.assertFalse((root / "flash/RECOVERY_REQUIRED.txt").exists())
            self.assertFalse(
                any(item.startswith(b"\xE3") for item in simulated.writes)
            )


if __name__ == "__main__":
    unittest.main()
