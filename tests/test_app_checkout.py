"""Exercise the shared Checkout action with in-memory controllers only."""

from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest

from openmaxfire import (
    PROFILES, AuditTrail, CapabilityUnavailableError, ControllerSession,
    SafetyInterlockError, SimulatedController,
)
from openmaxfire.app.checkout import Checkout


class AppCheckoutTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.checkout = Checkout()
        self.device = SimulatedController("fw271-format07", allow_writes=True)
        self.session = self.enterContext(
            ControllerSession.simulated(controller=self.device, audit=AuditTrail())
        )
        self.device.requests.clear()

    def run_action(self, mode="list", **params):
        result = self.checkout.handle(
            self.session, "checkout", {"mode": mode, **params}, self.folder
        )
        return json.loads(json.dumps(result, allow_nan=False))

    def test_catalog_and_partial_reports_do_not_query_the_device(self):
        catalog = self.checkout.handle(None, "checkout", {}, self.folder)
        self.assertIsNone(catalog["report"])
        self.assertEqual([r["number"] for r in catalog["rows"]], list(range(1, 46)))
        self.assertTrue(all(r["instruction"] and r["failure_hint"] for r in catalog["rows"]))
        empty = self.run_action()
        self.assertEqual(empty["counts"]["not_run"], 45)
        self.assertEqual(empty["rows"][39]["expectations"][0]["maximum"], "00")
        self.assertFalse(self.device.requests)
        first = self.run_action("read", number=2, operator="Alex")
        self.assertEqual(first["rows"][1]["outcome"], "pass")
        self.assertEqual(first["report"]["configuration_identity"]["serial_number"], "SIM00001")
        second = self.run_action("manual", number=17, observed=False, note="Observed separately")
        self.assertEqual(second["counts"]["executed"], 2)
        self.assertEqual(second["rows"][16]["outcome"], "fail")
        self.assertEqual(second["rows"][16]["observations"]["operator_note"], "Observed separately")
        self.assertEqual(second["report"]["operator_id"], "Alex")
        self.assertEqual(second["report"]["configuration_checksum"],
                         first["report"]["configuration_checksum"])
        before = len(self.device.requests)
        self.session.close()
        saved = self.run_action("report", export=True)
        self.assertEqual(len(self.device.requests), before)
        self.assertRegex(saved["file"], r"^checkout-[0-9a-f]{32}\.json$")
        raw = (self.folder / saved["file"]).read_text(encoding="utf-8")
        self.assertEqual(json.loads(raw), second["report"])
        self.assertEqual(saved["report"]["results"][1]["source"], "simulated")
        self.assertGreater(saved["report"]["results"][1]["audit_span"]["event_count"], 0)
        self.assertEqual(self.run_action("reset")["counts"]["executed"], 0)

    def test_read_batch_includes_operator_answers_and_preserves_contradictions(self):
        self.device.registers["C", 9] = 120
        result = self.run_action("read", observations={"17": True, "28": True, "35": False})
        self.assertEqual(result["counts"]["executed"], 20)
        self.assertEqual(result["rows"][16]["outcome"], "pass")
        self.assertEqual(result["rows"][27]["outcome"], "fail")
        self.assertEqual(result["rows"][34]["outcome"], "fail")
        for row in result["rows"]:
            if row["kind"] == "actuator":
                self.assertEqual(row["outcome"], "not_run")
        opposed = self.run_action("manual", number=4, observed=False)
        self.assertEqual(opposed["rows"][3]["outcome"], "indeterminate")
        self.assertEqual(opposed["rows"][3]["observations"]["register_outcome"], "pass")
        self.device.faults.drop_reads.add(("C", 3))
        missing = self.run_action("read", number=16)
        self.assertEqual(missing["rows"][15]["outcome"], "indeterminate")
        self.assertTrue(all(r.opcode == "R" for r in self.device.requests))

    def test_bank_change_and_reconnect_do_not_reuse_prior_passes(self):
        original = self.run_action("read")
        self.assertEqual(original["rows"][1]["outcome"], "pass")
        self.device.registers["A", 3] ^= 1
        changed = self.run_action("read", number=2)
        self.assertEqual([r["outcome"] for r in changed["rows"][:3]], ["not_run", "fail", "not_run"])
        self.assertNotEqual(changed["report"]["configuration_backup_sha256"],
                            original["report"]["configuration_backup_sha256"])
        with ControllerSession.simulated("fw271-format07") as other:
            fresh = self.checkout.handle(other, "checkout", {"mode": "report"}, self.folder)
            self.assertEqual(fresh["counts"]["executed"], 0)
            self.assertIsNone(fresh["report"]["configuration_backup_sha256"])

    def test_full_synthetic_suite_is_isolated_and_cannot_leak_into_session(self):
        for profile in PROFILES:
            device = SimulatedController(profile)
            with self.subTest(profile=profile.key), ControllerSession.simulated(controller=device) as s:
                device.requests.clear()
                result = self.checkout.handle(s, "checkout", {
                    "mode": "simulate", "apply": True, "operator": "demo",
                }, self.folder)
                self.assertFalse(device.requests)
                self.assertTrue(result["synthetic"])
                self.assertEqual(result["counts"]["executed"], 45)
                self.assertEqual(result["report"]["source"], "synthetic")
                self.assertEqual(result["report"]["operator_id"], "demo")
                self.assertEqual(result["counts"]["indeterminate"], 14 if profile.data_format == 4 else 0)
                self.assertEqual(result["report"]["passed"], profile.data_format != 4)
                for row in result["report"]["results"]:
                    self.assertEqual(row["source"], "synthetic")
                    self.assertIs(row["observations"]["synthetic"], True)
                self.assertEqual(self.checkout.handle(s, "checkout", {}, self.folder)["report"],
                                 result["report"])
                next_run = self.checkout.handle(s, "checkout", {"mode": "read", "number": 4}, self.folder)
                self.assertFalse(next_run["synthetic"])
                self.assertEqual(next_run["counts"]["executed"], 1)
                self.assertIsNone(next_run["report"]["configuration_identity"])

    def test_output_requests_need_explicit_authorization_and_simulator(self):
        for params in ({}, {"apply": False}, {"apply": 1}, {"apply": "yes"}):
            for n in (None, 9, 15, 20, 38, 43):
                with self.subTest(params=params, n=n), self.assertRaises((ValueError, PermissionError)):
                    self.run_action("simulate", number=n, **params)
        self.assertFalse(self.device.requests)
        self.session.connection = replace(self.session.connection, simulated=False)
        for n in (None, 9, 15, 18, 24, 38, 43, 45):
            with self.assertRaises(CapabilityUnavailableError):
                self.run_action("simulate", apply=True, number=n)
        read = self.run_action("read", number=4)
        self.assertEqual(read["rows"][3]["source"], "live_read_only")
        excluded = self.run_action("read", number=18)
        self.assertEqual(excluded["rows"][17]["outcome"], "not_run")
        manual = self.run_action("manual", number=18, observed=True)
        self.assertEqual(manual["rows"][17]["outcome"], "indeterminate")
        self.assertEqual(manual["rows"][17]["source"], "offline_observation")
        self.assertEqual(manual["report"]["source"], "mixed")
        self.assertTrue(all(r.opcode == "R" for r in self.device.requests))

    def test_simulated_cleanup_and_trace_only_rows(self):
        self.device.allow_writes = False
        with self.assertRaises(SafetyInterlockError):
            self.run_action("simulate", number=18, apply=True, observed=True)
        self.device.allow_writes = True
        pump = self.run_action("simulate", number=18, apply=True, observed=True)["rows"][17]
        self.assertEqual(pump["outcome"], "pass")
        self.assertTrue(pump["observations"]["cleanup_command_recorded"])
        self.assertFalse(pump["observations"]["physical_stop_verified"])
        self.device.requests.clear()
        plate = self.run_action("simulate", number=15, apply=True, observed=True)
        self.assertEqual(plate["rows"][14]["source"], "offline_observation")
        for n in (41, 44, 45):
            result = self.run_action("simulate", number=n, apply=True)
        self.assertTrue(result["synthetic"])
        self.assertEqual([r["outcome"] for r in result["rows"][40:]], ["pass"] * 5)
        self.assertFalse(self.device.requests)

    def test_manual_recorded_evidence_uses_vendor_rules_and_never_sends_commands(self):
        stale = self.run_action("manual", number=28, observations={
            "CR09": 125, "fresh": True, "position_confirmed": True, "stale_fields": ["CR09"],
        })
        self.assertEqual(stale["rows"][27]["outcome"], "indeterminate")
        feedback = self.run_action("manual", number=18, observations={
            "observed": True, "CR03": 4, "fresh": True,
        })
        self.assertEqual(feedback["rows"][17]["outcome"], "pass")
        trace = [{"elapsed_ms": 510, "register": "CR06", "value": 1, "fresh": True}]
        first = self.run_action("manual", number=44, observations={"trace": trace}, note="recording")
        self.assertEqual([r["outcome"] for r in first["rows"][42:44]], ["pass", "fail"])
        self.assertEqual(first["rows"][42]["observations"]["operator_note"], "recording")
        trace[0]["value"] = 2
        second = self.run_action("manual", number=43, observations={"trace": trace})
        self.assertEqual([r["outcome"] for r in second["rows"][42:44]], ["fail", "pass"])
        self.assertFalse(self.device.requests)

    def test_malformed_requests_do_not_poll_or_accept_paths(self):
        for params in (
            {"number": False}, {"number": 46}, {"observations": {"2": True}},
            {"observed": 1, "number": 17}, {"observations": {"17": "true"}},
            {"export": "../file"}, {"file": "report.json"}, {"path": "../file"},
        ):
            with self.subTest(params=params), self.assertRaises(ValueError):
                self.run_action("read", **params)
        for params in ({"number": 17}, {"number": 43, "observed": True},
                       {"number": 45, "observations": {"trace": [{}]}}):
            with self.assertRaises(ValueError):
                self.run_action("manual", **params)
        self.assertFalse(self.device.requests)
        self.assertFalse(list(self.folder.iterdir()))

    def test_prepare_verifies_once_then_guide_keeps_observations_and_isolates_examples(self):
        first = self.run_action("prepare", operator="Alex")
        self.assertEqual(first["counts"]["executed"], 3)
        self.assertEqual(first["counts"]["pass"], 3)
        self.assertEqual(sum(r.unit == "A" for r in self.device.requests), 256)
        self.assertTrue(all(r.opcode == "R" for r in self.device.requests))
        self.run_action("manual", number=17, observed=False, note="Recheck plates")
        before = list(self.device.requests)
        self.run_action("practice", number=5, apply=True, note="Example")
        self.run_action("practice", number=18, apply=True)
        result = self.run_action("automatic", apply=True)
        self.assertEqual(result["report"]["operator_id"], "Alex")
        self.assertEqual(result["report"]["started_at"], first["report"]["started_at"])
        self.assertEqual(result["counts"]["executed"], 14)
        self.assertEqual(result["rows"][16]["outcome"], "fail")
        self.assertEqual(result["rows"][16]["observations"]["operator_note"], "Recheck plates")
        self.assertEqual(result["rows"][4]["observations"]["operator_note"], "Example")
        self.assertTrue(result["synthetic"])
        for index in (4, 17, *range(37, 45)):
            self.assertEqual(result["rows"][index]["source"], "synthetic")
            self.assertEqual(result["rows"][index]["outcome"], "pass")
        self.assertEqual(self.device.requests, before)

    def test_guide_covers_all_rows_and_preserves_unpaired_firmware_uncertainty(self):
        for profile in PROFILES:
            device = SimulatedController(profile)
            with self.subTest(profile=profile.key), ControllerSession.simulated(controller=device) as s:
                self.checkout.handle(s, "checkout", {"mode": "prepare"}, self.folder)
                device.requests.clear()
                for number in range(4, 38):
                    self.checkout.handle(s, "checkout", {
                        "mode": "practice", "apply": True, "number": number,
                    }, self.folder)
                final = self.checkout.handle(s, "checkout", {
                    "mode": "automatic", "apply": True,
                }, self.folder)
                self.assertEqual(final["counts"]["executed"], 45)
                unpaired = profile.data_format == 4
                self.assertEqual(final["counts"]["indeterminate"], 14 if unpaired else 0)
                self.assertEqual(final["report"]["passed"], not unpaired)
                text = self.checkout.handle(s, "checkout", {"mode": "print"}, self.folder)["print_text"]
                self.assertIn("Includes synthetic examples", text)
                self.assertEqual("No BixCheck settings layout" in text, unpaired)
                self.assertFalse(device.requests)

    def test_guided_examples_are_explicit_and_never_run_on_a_live_connection(self):
        for mode, params in (("practice", {"number": 9}), ("automatic", {})):
            with self.assertRaises(PermissionError):
                self.run_action(mode, **params)
        for mode, params in (("practice", {}), ("practice", {"number": 3}),
                             ("practice", {"number": 38}), ("automatic", {"number": 43}),
                             ("automatic", {"observed": True}), ("prepare", {}), ("print", {})):
            with self.assertRaises(ValueError):
                self.run_action(mode, apply=True, **params)
        self.session.connection = replace(self.session.connection, simulated=False)
        for mode, params in (("practice", {"number": 18}), ("automatic", {})):
            with self.assertRaises(CapabilityUnavailableError):
                self.run_action(mode, apply=True, **params)
        self.assertFalse(self.device.requests)

    def test_print_is_a_snapshot_including_both_fuels_hints_and_sanitized_notes(self):
        self.run_action("prepare", operator="Alex")
        failed = self.run_action("manual", number=17, observed=False, note="Check\r\nagain\x1b")
        before = list(self.device.requests)
        text = self.run_action("print")["print_text"]
        self.assertIn("Operator   Alex", text)
        self.assertIn("SIM00001", text)
        self.assertIn("17   Fail", text)
        self.assertIn(failed["rows"][16]["failure_hint"], text)
        self.assertIn("Note   Check again\n", text)
        self.assertIn("45   Not run", text)
        self.assertIn("Fan Levels  A", text)
        self.assertIn("Fan Levels  B", text)
        self.assertIn(failed["report"]["configuration_backup_sha256"], text)
        self.device.registers["A", 3] ^= 1
        self.session.close()
        saved = self.run_action("print", export=True)
        self.assertRegex(saved["file"], r"^checkout-[0-9a-f]{32}\.txt$")
        self.assertEqual((self.folder / saved["file"]).read_text(encoding="utf-8"), text)
        self.assertEqual(self.device.requests, before)
        self.run_action("reset")
        empty = self.run_action("print")["print_text"]
        self.assertNotIn("Fan Levels", empty)
        self.assertIn("No matching settings image", empty)
