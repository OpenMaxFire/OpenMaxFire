"""Exercise Checkout through the same package exports an offline client uses."""

import json
import unittest

from openmaxfire import (
    PROFILES,
    PROFILES_BY_KEY,
    AuditTrail,
    CheckoutObservation,
    CheckoutOutcome,
    ControllerSession,
    ReadOnlyCheckoutRunner,
    SafetyInterlockError,
    SimulatedController,
    build_checkout_report,
    evaluate_checkout_input,
    evaluate_checkout_output,
    evaluate_checkout_sequence,
    evaluate_checkout_verification,
    execute_control,
    execute_simulated_checkout,
)


class CheckoutClientTests(unittest.TestCase):
    def test_other_workflows_cannot_enter_between_rows_or_during_polling(self):
        device = SimulatedController("fw271-format07", allow_writes=True)
        with ControllerSession.simulated(controller=device) as session:
            runner = ReadOnlyCheckoutRunner(session)

            def check_exclusion():
                with self.assertRaises(SafetyInterlockError):
                    execute_control(session, "off", authorize=False)
                return False

            def selected():
                yield 4
                check_exclusion()
                yield 16

            self.assertIs(runner.run_test(4, cancel=check_exclusion).outcome, CheckoutOutcome.PASS)
            self.assertEqual(len(runner.run_tests(selected())), 2)
            self.assertEqual(runner.run_report(selected()).counts["pass"], 2)
            # The service can delegate a passive test and the guard is released.
            self.assertIs(execute_simulated_checkout(session, 4).outcome, CheckoutOutcome.PASS)
            with self.assertRaises(PermissionError):
                execute_control(session, "off", authorize=False)
            self.assertTrue(all(request.opcode == "R" for request in device.requests))

    def test_read_only_batch_survives_disconnect_and_strict_json(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                device = SimulatedController(profile)
                device.registers["C", 9] = 128
                with ControllerSession.simulated(controller=device, audit=AuditTrail()) as session:
                    runner = ReadOnlyCheckoutRunner(session)
                    rows = runner.run_tests(
                        (1, 2, 3, 4, 9, 16, 17, 25, 28, 32, 38),
                        observations={17: True, 25: True, 28: True, 32: False},
                        notes={25: "21 °C — synthetic"},
                    )
                report = runner.report(rows, operator_id="offline client", include_unrun=True)
                data = json.loads(json.dumps(report.to_dict(), allow_nan=False))
                self.assertEqual(data["profile_key"], profile.key)
                self.assertEqual(data["source"], "simulated")
                self.assertEqual(data["operator_id"], "offline client")
                self.assertFalse(data["complete"])
                self.assertFalse(data["passed"])
                self.assertEqual(data["counts"]["executed"], 9)
                self.assertEqual(data["counts"]["not_run"], 36)
                self.assertEqual([row["test_number"] for row in data["results"]], list(range(1, 46)))
                results = {row["test_number"]: row for row in data["results"]}
                for n in (1, 2, 3):
                    self.assertEqual(results[n]["outcome"], "pass")
                    self.assertEqual(results[n]["observations"]["backup_sha256"],
                                     data["configuration_backup_sha256"])
                for n in (9, 38):
                    self.assertEqual(results[n]["outcome"], "not_run")
                self.assertEqual(results[25]["observations"]["operator_note"], "21 °C — synthetic")
                self.assertEqual(results[28]["outcome"],
                                 "indeterminate" if profile.data_format == 4 else "pass")
                self.assertEqual(results[32]["outcome"], "fail")
                self.assertTrue(all(request.opcode == "R" for request in device.requests))
                data["configuration_identity"]["serial_number"] = "altered by client"
                self.assertNotEqual(report.to_dict()["configuration_identity"],
                                    data["configuration_identity"])

    def test_no_prior_pass_reused_when_second_plate_signal_disappears(self):
        for profile in PROFILES:
            device = SimulatedController(profile)
            with self.subTest(profile=profile.key), ControllerSession.simulated(controller=device) as session:
                runner = ReadOnlyCheckoutRunner(session)
                self.assertIs(runner.run_test(16).outcome, CheckoutOutcome.PASS)
                device.faults.drop_reads.add(("C", 3))
                report = runner.run_report([16], observations={16: True})
                self.assertIs(report.results[15].outcome, CheckoutOutcome.INDETERMINATE)
                self.assertNotIn("CR03", report.results[15].observations)
                self.assertEqual(report.counts["pass"], 0)

    def test_same_format_does_not_authorize_mixing_tagged_backups(self):
        with ControllerSession.simulated("fw270-format07") as old:
            image = old.read_configuration_image()
        with ControllerSession.simulated("fw271-format07") as new:
            profile, identity = new.profile, new.identity
        self.assertEqual(image.data_format, profile.data_format)
        for n in (1, 2, 3):
            with self.subTest(test=n), self.assertRaisesRegex(ValueError, "configuration source"):
                evaluate_checkout_verification(n, identity, profile, probe=0, configuration=image)
        with self.assertRaisesRegex(ValueError, "configuration source"):
            build_checkout_report(profile, [], identity=identity, configuration=image)

    def test_cannot_combine_successful_halves_from_different_attempts(self):
        for profile in PROFILES:
            if profile.data_format == 4:
                continue
            delay = 2700 if profile.data_format == 5 else 510
            for n in (41, 43):
                with self.subTest(profile=profile.key, test=n):
                    steps = []
                    if n == 41:
                        steps.extend(CheckoutObservation(i * 1000, "SCAN", 0x49 if i == 1 else 0)
                                     for i in range(1, 7))
                        steps.extend(CheckoutObservation(i * 1000, "CR03", 0) for i in range(7, 67))
                    final = 66100 + delay if n == 41 else delay
                    first, second = [
                        evaluate_checkout_sequence(n, profile, [
                            *steps, CheckoutObservation(final, "CR06", value)
                        ]) for value in (1, 2)
                    ]
                    self.assertIs(first[0].outcome, CheckoutOutcome.PASS)
                    self.assertIs(second[1].outcome, CheckoutOutcome.PASS)
                    with self.assertRaisesRegex(ValueError, "same trace"):
                        build_checkout_report(profile, [first[0], second[1]])
                    report = build_checkout_report(profile, first)
                    self.assertEqual(report.counts["fail"], 1)
                    export = report.to_dict()
                    export["results"][n-1]["observations"]["trace"][-1]["value"] = 3
                    self.assertEqual(first[0].observations["trace"][-1]["value"], 1)
                    self.assertEqual(first[1].observations["trace"][-1]["value"], 1)

    def test_expired_confirmation_and_malformed_evidence_cannot_pass(self):
        profile = PROFILES_BY_KEY["fw271-format07"]
        for n, data, stale in (
            (25, {"CR04": 21, "plausible": True}, ["plausible"]),
            (28, {"CR09": 128, "position_confirmed": True}, ["position_confirmed"]),
            (31, {"CR0A": 128, "position_confirmed": True}, ["cr0a"]),
            (28, {"CR09": 128, "position_confirmed": True}, [None]),
            (32, {"connected": True}, ["connected"]),
        ):
            with self.subTest(test=n, stale=stale):
                evidence = {**data, "fresh": True, "stale_fields": stale}
                row = evaluate_checkout_input(n, profile, evidence)
                self.assertIs(row.outcome, CheckoutOutcome.INDETERMINATE)
                stale.clear()
                self.assertTrue(row.observations["stale_fields"])
        for invalid in (float("nan"), float("inf"), float("-inf"), b"\x80"):
            rows = [
                evaluate_checkout_input(28, profile, {
                    "CR09": invalid, "position_confirmed": True, "fresh": True,
                }),
                evaluate_checkout_output(18, profile, observed=True, cr03=invalid, fresh=True),
            ]
            report = build_checkout_report(profile, rows)
            self.assertEqual(report.counts["indeterminate"], 2)
            json.dumps(report.to_dict(), allow_nan=False)
