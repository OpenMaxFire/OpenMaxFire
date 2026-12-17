"""Re-evaluate the archived physical sessions from raw traffic only."""

from pathlib import Path
import runpy
import unittest

from openmaxfire import ControlOutcome


EXAMPLE = runpy.run_path(str(Path(__file__).resolve().parents[1] / "examples/replay_control.py"))
RECORDINGS = EXAMPLE["RECORDINGS"]
replay = EXAMPLE["replay"]
describe = EXAMPLE["describe"]


class ReplayControlTests(unittest.TestCase):
    def test_august_23_button_intervals_do_not_share_a_baseline(self):
        rec = replay(RECORDINGS["Aug 23 validation"])
        self.assertEqual(rec.profile_key, "fw202-format04")
        initial, on, up, down, off = rec.windows
        self.assertEqual([w.action for w in rec.windows[1:]], ["on", "up", "down", "off"])
        self.assertEqual({s.value for s in initial.states}, {0x20})
        self.assertEqual((on.reads, on.rx_bytes), (0, 0))
        self.assertEqual(up.first_rx_ns - on.sent_ns, 32_132_634_839)
        self.assertEqual(rec.evaluate(1).outcome, ControlOutcome.INDETERMINATE)
        self.assertIsNone(rec.evaluate(2).before)
        self.assertEqual(rec.evaluate(2).outcome, ControlOutcome.INDETERMINATE)
        self.assertEqual([s.value for s in up.states], [0x30] * 11)
        self.assertEqual([s.value for s in up.targets], [1] * 11)
        self.assertEqual([s.value for s in down.states], [0x30] * 5)
        self.assertEqual([s.value for s in down.targets], [0] * 5)
        step = rec.evaluate(3)
        self.assertEqual(step.outcome, ControlOutcome.VERIFIED)
        self.assertEqual(step.before, up.targets[-1])
        self.assertEqual({s.index for s in step.samples}, {0x0B})
        self.assertEqual([s.value for s in off.states], [0x20])
        self.assertEqual(rec.evaluate(4).outcome, ControlOutcome.INDETERMINATE)

    def test_august_30_immediate_cleanup_has_no_replies(self):
        rec = replay(RECORDINGS["Aug 30 startup"])
        initial, on, off = rec.windows
        self.assertEqual(off.sent_ns - on.sent_ns, 728_661_597)
        self.assertLess(initial.states[-1].monotonic_ns, on.sent_ns)
        for i in (1, 2):
            self.assertEqual((rec.windows[i].reads, rec.windows[i].rx_bytes), (1, 0))
            self.assertEqual(rec.evaluate(i).outcome, ControlOutcome.INDETERMINATE)
        recovery = replay(RECORDINGS["Aug 30 recovery"])
        self.assertEqual(recovery.evaluate(1).outcome, ControlOutcome.INDETERMINATE)
        self.assertEqual(len(recovery.windows[1].states), 1)
        sample = recovery.windows[1].states[0]
        self.assertEqual((sample.index, sample.value), (0x0C, 0x20))
        self.assertIn("21:19:05.431311", recovery.times[sample.monotonic_ns])

    def test_startup_silence_and_later_non_state_replies(self):
        rec = replay(RECORDINGS["J9/J10 startup"])
        initial, on, *offs = rec.windows
        self.assertEqual([w.action for w in offs], ["off"] * 26)
        self.assertEqual([s.value for s in initial.states], [0x20])
        self.assertIn("22:00:23.763994", rec.times[initial.states[0].monotonic_ns])
        self.assertTrue(all(w.rx_bytes == 0 for w in rec.windows[1:-1]))
        self.assertEqual(offs[-1].first_rx_ns - on.sent_ns, 27_149_388_473)
        self.assertEqual(offs[-1].rx_bytes, 206)
        for i in range(1, len(rec.windows)):
            self.assertFalse(rec.windows[i].states)
            self.assertEqual(rec.evaluate(i).outcome, ControlOutcome.INDETERMINATE)
        summary = "\n".join(describe(rec))
        self.assertIn("26 OFF attempts", summary)
        self.assertIn("No state sample. Total RX bytes=206", summary)

    def test_recovery_state_is_distinct_from_verification_of_the_button(self):
        rec = replay(RECORDINGS["J9/J10 recovery"])
        step = rec.evaluate(1)
        self.assertIsNone(step.before)
        self.assertEqual(step.outcome, ControlOutcome.INDETERMINATE)
        self.assertEqual([s.value for s in step.samples], [0x20] * 6)
        self.assertIn("22:01:58.986887", rec.times[step.samples[0].monotonic_ns])
        stable = replay(RECORDINGS["J9/J10 later stability check"])
        self.assertEqual([s.value for s in stable.windows[0].states], [0x20] * 10)

    def test_206_two_off_attempts_have_different_observed_results(self):
        earlier = replay(RECORDINGS["Before the unrecorded panel ON"])
        rec = replay(RECORDINGS["Panel startup and two remote OFF attempts"])
        self.assertEqual(rec.profile_key, "fw206-format05")
        self.assertEqual(earlier.profile_key, rec.profile_key)
        preflight = earlier.windows[0].states
        self.assertEqual(len(preflight), 51)
        self.assertEqual({s.value for s in preflight}, {0x10, 0x18})
        self.assertEqual([w.action for w in rec.windows], [None, "off", "off"])
        first, second = rec.evaluate(1), rec.evaluate(2)
        self.assertEqual(first.sent_ns - preflight[-1].monotonic_ns, 32_587_744_249)
        self.assertIsNone(first.before)
        self.assertEqual(first.outcome, ControlOutcome.INDETERMINATE)
        self.assertEqual([(s.index, s.value) for s in first.samples], [(9, 0x30)] * 2)
        self.assertEqual(second.before, first.samples[-1])
        self.assertEqual(second.sent_ns - second.before.monotonic_ns, 13_642_124_602)
        self.assertEqual([(s.index, s.value) for s in second.samples], [(9, 0x10)] * 2)
        self.assertEqual(second.outcome, ControlOutcome.ACCEPTED)
        self.assertIn("23:26:58.223237", rec.times[second.samples[0].monotonic_ns])
        self.assertIn("No shutdown observed", "\n".join(describe(rec)))
        cleanup = replay(RECORDINGS["Cleanup check"])
        self.assertEqual([s.value for s in cleanup.windows[0].states], [0x10] * 2)

    def test_later_off_is_passive_and_transition_time_is_bracketed(self):
        rec = replay(RECORDINGS["Later passive observation"])
        self.assertEqual(len(rec.windows), 1)
        samples = rec.windows[0].states
        self.assertEqual([s.value for s in samples], [0x10] * 145 + [0x20] * 14)
        self.assertIn("23:41:29.907099", rec.times[samples[144].monotonic_ns])
        self.assertIn("23:41:54.722898", rec.times[samples[145].monotonic_ns])
        with self.assertRaises(ValueError):
            rec.evaluate(0)

    def test_rejects_unidentified_reordered_and_mixed_recordings(self):
        command, replies = RECORDINGS["Aug 30 recovery"]
        with self.assertRaisesRegex(ValueError, "profile"):
            replay((command,))
        with self.assertRaisesRegex(ValueError, "unordered"):
            replay((replies, command))
        with self.assertRaisesRegex(ValueError, "profile"):
            replay((replies, *RECORDINGS["Cleanup check"]))
