"""Installed-client workflows through the package's public surface."""

import csv
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest

from examples.simulate_diagnostics import simulate
import openmaxfire as api


class DiagnosticTests(unittest.TestCase):
    def test_exports_resolve_and_are_unique(self):
        self.assertEqual(len(api.__all__), len(set(api.__all__)))
        for name in api.__all__:
            self.assertIsNotNone(getattr(api, name))

    def test_all_profiles_can_collect_diagnostics_without_writing(self):
        for profile in api.PROFILES:
            with self.subTest(profile=profile.key), api.ControllerSession.simulated(profile) as session:
                device = session.client.transport.controller
                result = api.collect_diagnostics(session, request_delay=0)
                data = json.loads(json.dumps(result.to_dict(), allow_nan=False))
                self.assertEqual(data["source"], "simulated")
                self.assertEqual(data["identity"]["profile_key"], profile.key)
                self.assertEqual(data["snapshot"]["profile_key"], profile.key)
                self.assertEqual([check["outcome"] for check in data["checks"]], ["pass"] * 3)
                self.assertEqual(result.backup.sha256, data["backup_sha256"])
                self.assertTrue(data["configuration"]["validation"]["valid"])
                self.assertTrue(all(r.opcode == "R" for r in device.requests))
                self.assertEqual([r.address for r in device.requests if r.unit == "A"], list(range(256)))
                self.assertFalse(result.features.control)
                self.assertEqual(result.features.checkout_actions, ())
                self.assertFalse(result.features.configuration_execution)
                self.assertTrue(result.features.read_only_services)
                self.assertEqual(result.features.calibration_previews, profile.data_format != 4)

    def test_readable_file_does_not_mean_valid_calibration(self):
        with api.ControllerSession.simulated("fw206-format05") as session:
            session.client.transport.controller.registers["A", 64] ^= 1
            report = api.collect_diagnostics(session, request_delay=0)
            self.assertEqual([check.outcome.value for check in report.checks], ["pass", "fail", "pass"])
            self.assertIsNone(report.to_dict()["configuration"]["fields"])
            self.assertFalse(report.backup.image.checksum_valid)

    def test_session_features_follow_actual_endpoint_and_closed_state(self):
        for profile in api.PROFILES:
            with self.subTest(profile=profile.key):
                with api.ControllerSession.simulated(profile, allow_writes=True, audit=api.AuditTrail()) as s:
                    features = api.session_features(s)
                    self.assertTrue(features.control)
                    self.assertTrue(features.configuration_execution)
                    self.assertEqual(len(features.checkout_actions), 9 if profile.data_format == 4 else 12)
                    self.assertEqual(len(features.checkout_unpaired), 14 if profile.data_format == 4 else 0)
                    s.connection = replace(s.connection, simulated=False)
                    self.assertFalse(api.session_features(s).control)
                    self.assertFalse(api.session_features(s).configuration_execution)
                    self.assertEqual(api.session_features(s).checkout_actions, ())
                    self.assertTrue(api.session_features(s).read_only_services)
                self.assertFalse(api.session_features(s).read_only_services)
                self.assertEqual(api.session_features(s).link_status, api.LinkStatus.CLOSED)

    def test_public_example_saves_a_replayable_portable_audit(self):
        for profile in api.PROFILES:
            with self.subTest(profile=profile.key), tempfile.TemporaryDirectory() as root:
                folder = Path(root) / "stove report Ω"
                data = simulate(profile.key, folder)
                replay = json.loads((folder / "replay.json").read_text(encoding="utf8"))
                self.assertEqual(replay["snapshot"]["profile_key"], profile.key)
                self.assertGreaterEqual(replay["parsed_frames"], 256)
                self.assertEqual(data["backup_sha256"], api.load_eeprom_backup(folder / "backup.json").sha256)
                with (folder / "readings.csv").open(encoding="utf8", newline="") as stream:
                    self.assertEqual(len(list(csv.DictReader(stream))), 3)

    def test_no_interchangeable_07_backups_even_in_checkout_verification(self):
        with api.ControllerSession.simulated("fw270-format07") as s:
            s.client.transport.controller = api.SimulatedController("fw271-format07")
            check = api.ReadOnlyCheckoutRunner(s).run_test(2)
            self.assertIs(check.outcome, api.CheckoutOutcome.INDETERMINATE)
            self.assertTrue(s.closed)

    def test_non_boolean_authorization_and_endpoint_swaps_never_issue_checkout(self):
        with api.ControllerSession.simulated(allow_writes=True) as s:
            endpoint = s.client.transport
            original = endpoint.controller
            original.allow_writes = "true"
            with self.assertRaises(api.SafetyInterlockError):
                api.execute_simulated_checkout(s, 9, authorize=True)
            original.allow_writes = True

            def swap():
                endpoint.controller = api.SimulatedController(allow_writes=True)
                return False

            result = api.execute_simulated_checkout(s, 9, authorize=True, cancel=swap)
            self.assertEqual(result.outcome, api.CheckoutOutcome.INDETERMINATE)
            self.assertFalse(original.command_values)
            self.assertFalse(endpoint.controller.command_values)

    def test_discovery_identity_and_capabilities_have_consistent_exports(self):
        for profile in api.PROFILES:
            with self.subTest(profile=profile.key):
                factory = api.SimulatedTransportFactory(profile)
                report = api.detect_controllers(("wrong", "SIM0"), request_delay=0, transport_factory=factory)
                data = json.loads(json.dumps(report.to_dict(), allow_nan=False))["results"]
                self.assertFalse(data[0]["attempts"][-1]["responded"])
                self.assertTrue(data[1]["attempts"][-1]["responded"])
                self.assertTrue(report.detected[0].support.supported)
                self.assertEqual(data[1]["identity"]["profile_key"], profile.key)
                self.assertEqual(data[1]["profile"], profile.to_dict())
                with api.ControllerSession.simulated(profile) as session:
                    identity, matched = session.client.identify_profile()
                    self.assertEqual(identity, report.detected[0].identity)
                    self.assertEqual(matched, profile)
                    self.assertEqual(session.capabilities, matched.capabilities)
                    recorded = profile.data_format in (4, 5)
                    self.assertEqual(session.capabilities.available("monitor"), recorded)
                    self.assertFalse(session.capabilities.available("configuration_write"))

    def test_client_can_render_every_checkout_and_control_plan_as_strict_json(self):
        for profile in api.PROFILES:
            with self.subTest(profile=profile.key), api.ControllerSession.simulated(profile) as s:
                snapshot = s.poll_snapshot()
                for number in range(1, 46):
                    plan = api.plan_checkout_test(number, profile)
                    data = json.loads(json.dumps(plan.to_dict(), allow_nan=False))
                    self.assertEqual(data["profile_key"], profile.key)
                    self.assertEqual(data["test"]["number"], number)
                    self.assertEqual(data["test"]["key"], api.checkout_test(number).key)
                for action in api.ControlAction:
                    level = 5 if action.value == "set_level" else None
                    plan = api.plan_control(action, profile, snapshot, target_level=level)
                    data = json.loads(json.dumps(plan.to_dict(), allow_nan=False))
                    self.assertEqual(data["profile_key"], profile.key)
                    self.assertEqual(data["action"], action.value)
                    self.assertEqual(data["target_level"], level)

    def test_in_memory_audit_can_be_saved_after_close_and_replayed(self):
        audit = api.AuditTrail(session_id="test-app")
        with api.ControllerSession.simulated(audit=audit) as session:
            expected = session.poll_snapshot()
        exported = json.loads(json.dumps(audit.to_dict(), allow_nan=False))
        self.assertTrue(exported["closed"])
        self.assertEqual(exported["span"], audit.span().to_dict())
        with tempfile.TemporaryDirectory() as folder:
            path = audit.write_jsonl(Path(folder) / "subfolder" / "traffic.jsonl")
            replay = api.replay_capture(path)
            self.assertEqual(replay.typed_snapshot().profile_key, expected.profile_key)
            self.assertEqual(replay.rx_bytes, audit.span().rx_bytes)
            self.assertEqual(replay.traffic_events, len(exported["events"]))
            with self.assertRaises(FileExistsError):
                audit.write_jsonl(path)

    def test_unresponsive_discovery_closes_the_audit(self):
        audit = api.AuditTrail()
        with self.assertRaises(api.OpenMaxFireError):
            api.ControllerSession.connect(
                "absent", request_delay=0, transport_factory=api.SimulatedTransportFactory(), audit=audit
            )
        self.assertTrue(audit.closed)
