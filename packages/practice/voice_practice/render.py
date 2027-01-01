"""Turn a written two-person call into a phone-quality recording.

The caller is on the left channel and the agent on the right.
"""

import json
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from voice_core import Call, Turn

PHONE_RATE = 8000


@dataclass(frozen=True)
class Line:
    speaker: str
    text: str
    gap: float  # seconds after all earlier speech ends; negative means they overlap
    say: str  # what the voice is given, such as Devanagari for Hindi
    stop_after: float | None = None  # the speaker goes silent after this many seconds


Speak = Callable[[str, str], tuple[np.ndarray, int]]


def load_script(path: Path) -> tuple[dict, list[Line]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    lines = [
        Line(x["speaker"], x["text"], x["gap"], x.get("say", x["text"]), x.get("stop_after"))
        for x in data["lines"]
    ]
    return data, lines


def to_phone(samples: np.ndarray, rate: int) -> np.ndarray:
    """Keep 300-3400 Hz, as a phone line does, and resample to 8 kHz."""
    spectrum = np.fft.rfft(samples)
    freq = np.fft.rfftfreq(len(samples), 1 / rate)
    spectrum[(freq < 300) | (freq > 3400)] = 0
    clean = np.fft.irfft(spectrum, len(samples))
    at = np.arange(0, len(samples) / rate, 1 / PHONE_RATE)
    return np.interp(at, np.arange(len(samples)) / rate, clean).astype(np.float32)


def trim(samples: np.ndarray) -> np.ndarray:
    """Remove silence at both ends, so that gaps in the script are the gaps people hear."""
    loud = np.flatnonzero(np.abs(samples) > np.abs(samples).max() * 0.03)
    return samples[loud[0] : loud[-1] + 1]


def place(lines: list[Line], lengths: list[float]) -> list[Turn]:
    turns, previous_end = [], 0.0
    for line, length in zip(lines, lengths, strict=True):
        start = max(0.0, previous_end + line.gap)
        turns.append(Turn(line.speaker, start, start + length, line.text))
        previous_end = max(previous_end, start + length)
    return turns


def render(call_id: str, version: str, lines: list[Line], speak: Speak, out: Path) -> Call:
    clips = []
    for line in lines:
        clip = trim(to_phone(*speak(line.speaker, line.say)))
        if line.stop_after is not None:
            clip = clip[: int(line.stop_after * PHONE_RATE)]
        clips.append(clip / np.abs(clip).max() * 0.7)
    turns = place(lines, [len(c) / PHONE_RATE for c in clips])

    total = int((max(t.end for t in turns) + 0.5) * PHONE_RATE)
    noise = np.random.default_rng(0).normal(0, 0.0015, (total, 2)).astype(np.float32)
    for turn, clip in zip(turns, clips, strict=True):
        at = int(turn.start * PHONE_RATE)
        noise[at : at + len(clip), 0 if turn.speaker == "caller" else 1] += clip

    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(PHONE_RATE)
        f.writeframes((np.clip(noise, -1, 1) * 32767).astype("<i2").tobytes())
    return Call(call_id, version, turns)
