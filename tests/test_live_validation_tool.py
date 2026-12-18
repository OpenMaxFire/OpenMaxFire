import importlib.util
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from openmaxfire import SimulatedController


TOOL_PATH = Path(__file__).parents[1] / "tools" / "live_validation_session.py"
SPEC = importlib.util.spec_from_file_location("live_validation_session", TOOL_PATH)
assert SPEC is not None and SPEC.loader is not None
live_validation = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = live_validation
SPEC.loader.exec_module(live_validation)


class LiveValidationToolTests(unittest.TestCase):
    def _control_fixture(self, *, allow_writes=True):
        device = SimulatedController("fw202-format04", allow_writes=allow_writes)
        audit = live_validation.AuditTrail(session_id="control-guards")
        session = self.enterContext(
            live_validation.ControllerSession.simulated(controller=device, audit=audit)
        )
        # Advance deadlines without waiting or changing sample timestamps.
        clock = 0.0

        def advance(seconds):
            nonlocal clock
            clock += seconds

        self.enterContext(patch.object(live_validation.time, "sleep", side_effect=advance))
        self.enterContext(patch.object(live_validation.time, "monotonic", lambda: clock))
        self.enterContext(redirect_stdout(io.StringIO()))
        return session, device

    def _run_sequence(self, session, *, phrase=lambda required: True, observed="yes"):
        console = SimpleNamespace(
            phrase=lambda prompt, required: phrase(required),
            confirm=lambda statement: True,
            observation=lambda prompt: observed if "increase" in prompt else "yes",
        )
        steps = live_validation._run_control_tests(
            session, session.audit, console, include_start=True, start_observe_seconds=0
        )
        return {step["key"]: step for step in steps}

    @staticmethod
    def _writes(device):
        return [request.value for request in device.requests if request.opcode == "W"]

    def test_queued_off_polls_do_not_confirm_shutdown(self):
        session, device = self._control_fixture(allow_writes=False)
        for _ in range(2):
            for address in range(15):
                session.client.read_register(address)
        device.telemetry[0x0C] = 0x43
        result = live_validation._recover_remote_off(
            session, timeout_seconds=4, retry_interval=0
        )
        self.assertFalse(result["verified"])
        self.assertFalse(result["shutdown_accepted"])
        self.assertFalse(result["fully_off"])
        self.assertGreater(result["queued_frames_excluded"], 30)
        self.assertEqual([s["phase"] for s in result["fresh_state_samples"]], ["operating"] * 2)
        self.assertFalse(device.command_values)

    def test_cooldown_confirms_shutdown_without_claiming_off(self):
        session, device = self._control_fixture()
        device.telemetry[0x0C] = 0x43
        device.faults.off_cooldown_polls = 3
        result = live_validation._recover_remote_off(session)
        self.assertTrue(result["shutdown_accepted"])
        self.assertFalse(result["fully_off"])
        self.assertEqual(result["safe_state_phase"], "cooldown")
        self.assertEqual(self._writes(device), [0x11, 0x11])

    def test_start_rechecks_inputs_and_off_after_authorization(self):
        session, device = self._control_fixture()
        for cr02, phase in ((0x20, 0x20), (0x40, 0x20), (0, 0x10), (0, 0x43)):
            with self.subTest(inputs=cr02, phase=phase):
                device.registers["C", 2] = 0
                device.telemetry[0x0C] = 0x20
                session.poll_snapshot()

                def authorize(required):
                    if required == live_validation.START_PHRASE:
                        device.registers["C", 2] = cr02
                        device.telemetry[0x0C] = phase
                    return True

                with self.assertRaises(live_validation.SessionAborted):
                    self._run_sequence(session, phrase=authorize)
                self.assertEqual(self._writes(device), [])

    def test_queued_off_state_cannot_authorize_start_after_telemetry_stops(self):
        session, device = self._control_fixture()
        session.client.read_register(0)
        del device.telemetry[0x0C]
        with self.assertRaises(live_validation.SessionAborted):
            self._run_sequence(session)
        self.assertEqual(self._writes(device), [])

    def test_interrupted_start_observation_still_begins_off_recovery(self):
        session, device = self._control_fixture()

        def interrupted(prompt):
            raise KeyboardInterrupt

        console = SimpleNamespace(
            phrase=lambda prompt, required: True,
            confirm=lambda statement: True,
            observation=interrupted,
        )
        with self.assertRaises(KeyboardInterrupt):
            live_validation._run_control_tests(
                session, session.audit, console, include_start=True, start_observe_seconds=0
            )
        self.assertEqual(self._writes(device), [0x12, 0x11, 0x11])

    def test_skipped_or_unverified_up_never_sends_down_and_still_recovers(self):
        session, device = self._control_fixture()
        for reason in ("declined", "unobserved", "ignored", "limit", "open"):
            with self.subTest(reason=reason):
                device.registers["C", 2] = 0
                device.telemetry[0x0B] = 7 if reason == "limit" else 0
                device.requests.clear()
                prompts = []

                def authorize(required):
                    prompts.append(required)
                    if required == "SEND UP" and reason == "open":
                        device.registers["C", 2] = 0x20
                    return required != "SEND UP" or reason != "declined"

                apply = device._apply_remote_button

                def ignore_up(value):
                    if reason == "ignored" and value == 0x14:
                        return None
                    return apply(value)

                with patch.object(device, "_apply_remote_button", side_effect=ignore_up):
                    steps = self._run_sequence(
                        session, phrase=authorize,
                        observed="unknown" if reason == "unobserved" else "yes",
                    )
                self.assertNotIn("SEND DOWN", prompts)
                self.assertEqual(steps["remote-down-restore"]["status"], "skipped")
                expected = [0x14] if reason in ("ignored", "unobserved") else []
                self.assertEqual(self._writes(device), [0x12, *expected, 0x11, 0x11])

    def test_verified_up_requires_unchanged_selection_after_down_prompt(self):
        session, device = self._control_fixture()
        for changed in (False, True):
            with self.subTest(changed=changed):
                device.requests.clear()
                device.telemetry[0x0B] = 2

                def authorize(required):
                    if required == "SEND DOWN" and changed:
                        device.telemetry[0x0B] = 4
                    return True

                steps = self._run_sequence(session, phrase=authorize)
                self.assertEqual(steps["remote-up"]["status"], "pass")
                down = steps["remote-down-restore"]
                self.assertEqual(down["status"], "error" if changed else "pass")
                expected = [] if changed else [0x18]
                self.assertEqual(self._writes(device), [0x12, 0x14, *expected, 0x11, 0x11])
                self.assertEqual(device.telemetry[0x0B], 4 if changed else 2)

    def test_evidence_backed_mask_and_range_evaluation(self):
        door_open = live_validation.Interaction(
            "door", "Door", "", 0x02, expected=0x20, mask=0x20
        )
        self.assertEqual(live_validation._evaluate([0x32, 0x72], door_open)[0], "pass")
        self.assertEqual(live_validation._evaluate([0x12], door_open)[0], "fail")

        centered = live_validation.Interaction(
            "pot", "Pot", "", 0x09, minimum=0x60, maximum=0x90
        )
        self.assertEqual(live_validation._evaluate([0x78, 0x79], centered)[0], "pass")
        self.assertEqual(live_validation._evaluate([0xFF], centered)[0], "fail")

    def test_simulated_automatic_run_writes_complete_evidence(self):
        parser = live_validation.build_parser()
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "session"
            args = parser.parse_args(
                [
                    "--simulate",
                    "--output-dir",
                    str(output),
                    "--identity-repeats",
                    "2",
                    "--snapshot-cycles",
                    "1",
                    "--eeprom-copies",
                    "1",
                    "--request-delay",
                    "0",
                ]
            )
            live_validation._validate_args(parser, args)
            with redirect_stdout(io.StringIO()):
                code, destination = live_validation.run(args)
            self.assertEqual(code, 0)
            self.assertEqual(destination, output)
            self.assertTrue((output / "traffic.jsonl").is_file())
            self.assertTrue((output / "summary.json").is_file())
            self.assertTrue((output / "RESULTS.md").is_file())
            self.assertTrue((output / "backups" / "eeprom-01.json").is_file())
            summary = json.loads((output / "summary.json").read_text())
            self.assertEqual(summary["session_status"], "completed")
            self.assertEqual(summary["identity"]["profile_key"], "fw202-format04")
            self.assertGreater(summary["audit_span"]["event_count"], 0)
            traffic = [
                json.loads(line)
                for line in (output / "traffic.jsonl").read_text().splitlines()
            ]
            transmitted = [
                event["data_ascii"]
                for event in traffic
                if event.get("event") == "traffic" and event.get("direction") == "tx"
            ]
            self.assertTrue(transmitted)
            self.assertTrue(all(value[1] == "R" for value in transmitted))
            forbidden = ("CW", "AW", "DW", "EA", "E3", "ED")
            self.assertFalse(
                any(value.startswith(forbidden) for value in transmitted)
            )

    def test_control_phase_refusal_transmits_nothing(self):
        class RefusingConsole:
            @staticmethod
            def phrase(prompt, required):
                return False

        audit = live_validation.AuditTrail(session_id="refuse-control")
        with live_validation.ControllerSession.simulated(
            "fw202-format04", allow_writes=True, audit=audit
        ) as session:
            before = len(session.client.transport.transport.controller.requests)
            with redirect_stdout(io.StringIO()):
                results = live_validation._run_control_tests(
                    session,
                    audit,
                    RefusingConsole(),
                    include_start=True,
                    start_observe_seconds=0,
                )
            after = len(session.client.transport.transport.controller.requests)
        self.assertEqual(before, after)
        self.assertEqual(results[0]["status"], "skipped")

    def test_cold_control_phase_without_start_transmits_nothing(self):
        class AcceptingConsole:
            @staticmethod
            def phrase(prompt, required):
                return True

            @staticmethod
            def confirm(statement):
                return True

        audit = live_validation.AuditTrail(session_id="cold-control")
        with live_validation.ControllerSession.simulated(
            "fw202-format04", allow_writes=True, audit=audit
        ) as session:
            controller = session.client.transport.transport.controller
            before = len(controller.requests)
            with redirect_stdout(io.StringIO()):
                results = live_validation._run_control_tests(
                    session,
                    audit,
                    AcceptingConsole(),
                    include_start=False,
                    start_observe_seconds=0,
                )
            after = len(controller.requests)
        self.assertEqual(before, after)
        self.assertEqual([item["status"] for item in results], ["skipped"] * 4)

    def test_remote_observation_survives_snapshot_timeout(self):
        class ObservingConsole:
            @staticmethod
            def phrase(prompt, required):
                return True

            @staticmethod
            def observation(prompt):
                return "yes"

        class FakeClient:
            @staticmethod
            def remote_button(button):
                return type("Receipt", (), {"request": b"CW0E14"})()

        class FakeSession:
            client = FakeClient()

        audit = live_validation.AuditTrail(session_id="snapshot-timeout")
        with (
            patch.object(live_validation, "_drain_pending_frames", return_value=7),
            patch.object(
                live_validation,
                "_control_snapshot",
                side_effect=[SimpleNamespace(target_heat_level=3), TimeoutError("snapshot unavailable")],
            ),
            patch.object(live_validation.time, "sleep"),
        ):
            with redirect_stdout(io.StringIO()):
                result = live_validation._send_remote_button(
                    FakeSession(),
                    audit,
                    ObservingConsole(),
                    live_validation.RemoteButton.UP,
                    key="remote-up",
                    title="Remote UP",
                    observation_prompt="Did it move?",
                )
        self.assertEqual(result["status"], "indeterminate")
        observations = result["observations"]
        self.assertFalse(observations["selection_verified"])
        self.assertEqual(observations["operator_observed_expected_effect"], "yes")
        self.assertIsNone(observations["after"])
        self.assertEqual(
            observations["post_command_snapshot_error"], "snapshot unavailable"
        )

    def test_off_recovery_retries_until_state_is_verified(self):
        class FakeClient:
            transport = SimpleNamespace(read_available=lambda: b"")

            def __init__(self):
                self.requests = []

            def remote_button(self, button):
                self.requests.append(button)
                return SimpleNamespace(request=b"CW0E11")

        class FakeSnapshot:
            fresh = True
            profile_key = "fw202-format04"

            def __init__(self, phase):
                self.operating_state = SimpleNamespace(phase=phase)

            def to_dict(self):
                return {"operating_state": {"phase": self.operating_state.phase}}

        class FakeSession:
            profile = SimpleNamespace(key="fw202-format04")

            def __init__(self):
                self.client = FakeClient()
                self.polls = 0
                self.identity = SimpleNamespace(data_format=0x04)
                self.monitor = SimpleNamespace(
                    telemetry_observed_monotonic_ns=lambda index: self.state_sample_ns
                )
                self.state_sample_ns = None

            def poll_snapshot(self, *, request_delay):
                self.polls += 1
                if self.polls == 1:
                    raise TimeoutError("firmware temporarily deaf")
                if self.polls == 2:
                    self.state_sample_ns = live_validation.time.perf_counter_ns()
                    return FakeSnapshot("prefill")
                self.state_sample_ns = live_validation.time.perf_counter_ns()
                return FakeSnapshot("off")

        session = FakeSession()
        result = live_validation._recover_remote_off(
            session,
            timeout_seconds=1.0,
            retry_interval=0,
        )
        self.assertTrue(result["verified"])
        self.assertTrue(result["shutdown_accepted"])
        self.assertTrue(result["fully_off"])
        self.assertEqual(result["safe_state_phase"], "off")
        self.assertEqual(result["attempts"], 4)
        self.assertEqual(result["requests_hex"], ["43 57 30 45 31 31"] * 4)
        self.assertIn("temporarily deaf", result["errors"][0])
        self.assertEqual(result["state_telemetry_index"], "T0C")
        self.assertEqual(len(result["fresh_state_samples"]), 3)

    def test_off_recovery_rejects_retained_precommand_off_state(self):
        class FakeClient:
            transport = SimpleNamespace(read_available=lambda: b"")

            def remote_button(self, button):
                return SimpleNamespace(request=b"CW0E11")

        class FakeSnapshot:
            fresh = True
            profile_key = "fw202-format04"
            operating_state = SimpleNamespace(phase="off")

            @staticmethod
            def to_dict():
                return {"operating_state": {"phase": "off"}}

        class FakeSession:
            profile = SimpleNamespace(key="fw202-format04")

            def __init__(self):
                self.client = FakeClient()
                self.identity = SimpleNamespace(data_format=0x04)
                self.polls = 0
                self.state_sample_ns = 1
                self.monitor = SimpleNamespace(
                    telemetry_observed_monotonic_ns=lambda index: self.state_sample_ns
                )

            def poll_snapshot(self, *, request_delay):
                self.polls += 1
                if self.polls > 1:
                    self.state_sample_ns = live_validation.time.perf_counter_ns()
                return FakeSnapshot()

        result = live_validation._recover_remote_off(
            FakeSession(),
            timeout_seconds=1.0,
            retry_interval=0,
            required_fresh_state_samples=1,
        )
        self.assertTrue(result["verified"])
        self.assertEqual(result["attempts"], 2)
        self.assertEqual(len(result["fresh_state_samples"]), 1)

    def test_nonempty_destination_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary)
            (destination / "existing.txt").write_text("preserve me")
            with self.assertRaises(FileExistsError):
                live_validation._prepare_output_directory(destination)


if __name__ == "__main__":
    unittest.main()
