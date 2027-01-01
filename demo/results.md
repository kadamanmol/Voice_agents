# Live test results

## Round 1, 1 January 2027

One person tested version 0 of each agent in the browser. Three calls were long enough to score. This is a first look, not proof.

| | English before | English after | Hinglish before | Hinglish after |
| --- | --- | --- | --- | --- |
| Call length | 6 s, ended during the opening | 54 s | 60 s | 100 s |
| Middle reply delay | No data | 1.5 s | 4.8 s | 2.3 s |
| Slowest reply | No data | 2.0 s | 6.7 s | 2.7 s |
| Stopped for "okay" | No data | No | Yes | Not tested: it was said after the agent had finished |
| Dates spoken as digits | No data | None | 2 turns | None |
| Appointment agreed | No | Yes | No | No |

- **Reply delay halved in Hinglish**, but both improved agents still miss the target of 1.2 seconds.
- **Mishearing was the biggest problem.** In both Hinglish calls the agent did not understand "are you a robot?". A second speech model also struggled with the recordings, so noise or the microphone may be part of the cause.
- The improved English agent offered three times at once. Its prompt allows two.

**Changed for version 1, in all four agents:** Retell's "accurate" listening mode, four boosted words, and Indian English added to the English agents. Both versions got the same change, so the comparison is still about script and turn-taking. Accurate mode may add delay, which round 2 will show.

Caller times come from Retell's word timings. Agent times come from the audio. `score_live_calls.py` repeats the measurement.
