# Live test results

"Before" agents are slow on purpose: we set them up to behave like a poor agent. The gap shows what the settings can change, not how much a real customer's agent would improve.

## Round 2, 1 January 2027

The same person tested version 1. All calls lasted over a minute.

| | English before | English after | Hinglish before (two calls) | Hinglish after |
| --- | --- | --- | --- | --- |
| Middle reply delay | 5.0 s | 2.8 s | 4.8 s and 4.7 s | 1.2 s |
| Slowest reply | 5.3 s | 2.9 s | 4.9 s | 1.9 s |
| Stock phrases | 1 | 0 | 6 and 3 | 0 |
| Dates spoken as digits | 2 turns | None | None | None |
| Booking confirmed by the agent | Almost, then interrupted | No, still asking at the end | No | Yes |
| Understood "are you a robot?" | No | Yes | Not reached | Yes |

- **Hinglish is the clearest result.** The improved agent nearly met the 1.2 second target and completed the booking.
- **English is not a clean test.** Other people talking in the room were heard as the caller, which delayed and interrupted both agents.
- **Our mistake:** the improved agents never asked for the caller's name. The English one also still offered three times.

**Changed for version 2, improved agents only:** they must get the service, day, time and name before booking, and offer exactly two times. Not yet tested in a call.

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

## The call report against Retell's word timings

The report works from the recording alone. We ran it on three noisy live calls and compared the middle reply delay with the one based on Retell's word timings.

| Call | Retell timings | Call report |
| --- | --- | --- |
| English, before | 4.95 s | 4.67 s |
| English, after | 1.49 s | 1.54 s |
| Hinglish, before | 4.66 s | 4.03 s |

The two did not agree on how often the agent talked over the caller: Retell timings gave 1, 0 and 1, and the report gave 0, 0 and 2. Other people were talking in the room. Quiet calls are needed to judge that score.

We chose the speech detector's setting using these same calls, so this is not an independent check. No human listeners have been compared with the scores yet.
