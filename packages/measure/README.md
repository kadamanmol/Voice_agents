# Measure

Turns a call into scores and marked moments.

- `audio.py` finds when each person speaks, from a recording with the caller on the left and the agent on the right.
- `scoring.py` finds slow replies, talking over the caller, stopping for a short "okay", stock phrases, long sentences, several questions at once, and dates or amounts written as digits.

Known limits: it needs a transcript and a separate channel for each speaker. Stock phrases are a short fixed list. It does not yet score mishearing or wrong pronunciation.
