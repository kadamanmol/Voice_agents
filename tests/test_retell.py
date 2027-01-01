import wave

import numpy as np
from voice_connectors.retell import to_call


def word(text, start, end):
    return {"word": text, "start": start, "end": end}


def test_call_from_retell(tmp_path):
    rate = 8000
    audio = np.zeros((rate * 6, 2), dtype="<i2")
    audio[rate * 3 : rate * 5, 1] = 9000
    audio[:, 0] = np.random.default_rng(0).integers(-900, 900, len(audio))  # a noisy room
    path = tmp_path / "call.wav"
    with wave.open(str(path), "wb") as f:
        f.setparams((2, 2, rate, 0, "NONE", ""))
        f.writeframes(audio.tobytes())
    details = {
        "call_id": "c",
        "agent_name": "Demo",
        "agent_version": 0,
        "transcript_object": [
            {"role": "user", "words": [word("Hi ", 0.5, 0.8), word("there", 1.0, 1.3)]},
            {"role": "user", "words": [word("(unintelligible audio)", -1, -1)]},
            {"role": "agent", "words": [word("Hello.", 3.0, 5.0)]},
        ],
    }
    turns = to_call(details, path).turns
    assert [(t.speaker, t.text) for t in turns] == [("caller", "Hi there"), ("agent", "Hello.")]
    assert turns[0].end == 1.3
    assert abs(turns[1].start - 3) < 0.05
