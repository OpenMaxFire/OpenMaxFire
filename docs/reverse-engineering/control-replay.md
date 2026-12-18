# What the recorded button tests establish

After installing OpenMaxFire from this checkout, run
`python examples/replay_control.py` from the repository root. The
[example](../../examples/replay_control.py) reads archived serial traffic.
It neither opens a port nor sends commands. Run
`python -m unittest discover -s tests -p test_replay_control.py` for the
[regression checks](../../tests/test_replay_control.py).

## How the replay counts evidence

Each remote button opens an observation window that ends at the next button
or the end of its associated recordings. After validating the raw files and
controller identity with `replay_capture`, the example times every transmission
and complete response. Only a new state or selected-level byte counts as a
sample. Repeated snapshots, other replies and operator recollections cannot
replace one.

The example sends these observations to `evaluate_control_step` with
`timed_out=True` because each recorded window has closed. A missing baseline
or insufficient observations yield `indeterminate`. The replay uses the last
relevant sample in the immediately preceding window, shows its age and
never carries it across an intervening button. It groups the named files
from a single incident on the same recorder's monotonic clock. Gaps between
files remain unobserved. Matching a transition across a gap cannot establish
which event caused it. The recorded ages are descriptive and do not define
a live freshness policy.

Times below are UTC in 2026. They refer to raw response completion, which
can precede the timestamp of a saved monitor snapshot.

## Firmware 2.02, August 23

The [validation audit](../../research/live/2026-08-23-fw202-control-faults/validation/traffic.jsonl)
contains four remote buttons. State comes from T0C and selection from T0B.

| Button time | Evidence up to the next button or file end | Result |
| --- | --- | --- |
| 22:04:59.719339 ON | No read requests or received bytes before UP. This interval cannot establish a stalled UART. | Indeterminate |
| 22:05:28.628434 UP | Eleven Prefill samples and eleven selections of level 2. No selection was observed between ON and UP. | Indeterminate |
| 22:06:11.563440 DOWN | Selection moved from 2 to 1 and remained there for five samples. State was still Prefill. | Verified selection change |
| 22:06:30.613647 OFF | One Off byte at 22:07:02.423712. | Indeterminate |

The selected level does not establish the operating heat level during Prefill.

## Firmware 2.02, August 30

The [first startup recording](../../research/live/2026-08-30-fw202-compatibility/README.md)
has ON at 21:16:03.899016 and an attempted OFF 0.729 seconds later. Each was
followed by one read request and zero received bytes. The three Prefill
observations described in the session notes were never captured. A separate
OFF at 21:17:33.322154 was followed by one recorded Off byte at 21:19:05.431311.

The [J9/J10 recording](../../research/live/2026-08-30-fw202-compatibility/j9-j10-startup-test/README.md)
has one Off sample at 22:00:23.763994, before ON at 22:00:24.646829.
During the next 27.149 seconds, the host transmitted 26 OFF attempts and
repeated reads before receiving a single byte. The ensuing 206 received
bytes contained no T0C. The original recorder reused the old Off sample.
None of the 26 attempts verifies shutdown.

After a separate OFF at 22:01:36.948989, the next monitor recorded six
Off samples beginning at 22:01:58.986887. The later stability check
contained ten distinct Off samples. These establish the observed end
state. The recovery recording has no pre-command state baseline.

## Firmware 2.06, August 30

The [session notes report an ON press at the panel](../../research/live/2026-08-30-fw206-compatibility/live-qualification/README.md)
between recordings. All 51 state samples in the preceding input check
were Cooldown. Its last T09 was 32.588 seconds before the first remote OFF.

| Remote OFF | Recorded T09 evidence | Result |
| --- | --- | --- |
| 23:26:27.602845 | Prefill at 23:26:30.092407 and 23:26:35.027089. No pre-command Prefill sample. | Indeterminate. No shutdown observed. |
| 23:26:48.669208 | Last Prefill 13.642 seconds earlier. Cooldown at 23:26:58.223237 and 23:27:03.103174. | Accepted. Fully Off remains unconfirmed in this window. |

Two subsequent cleanup readings also showed Cooldown. The independent
long monitor contains 145 Cooldown samples followed by 14 Off samples.
The last Cooldown at 23:41:29.907099 and the first Off at 23:41:54.722898
bound the transition. Within that interval there were 19.912 seconds
between received bytes. The exact transition time is unknown. The passive
observations do not upgrade either earlier command verdict.
