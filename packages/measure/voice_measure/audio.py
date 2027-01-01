"""Find speech in a recording that keeps each speaker on a separate channel."""

import wave
from pathlib import Path

import numpy as np
from voice_core import Call, Turn

FRAME_SECONDS = 0.02


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    """Return samples shaped (frames, channels) between -1 and 1, and the sample rate."""
    with wave.open(str(path), "rb") as f:
        if f.getsampwidth() != 2:
            raise ValueError(f"{path}: expected 16-bit audio")
        data = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2")
        return data.reshape(-1, f.getnchannels()).astype(np.float32) / 32768, f.getframerate()


def speech_segments(
    samples: np.ndarray, rate: int, *, max_gap: float = 0.45, min_length: float = 0.1
) -> list[tuple[float, float]]:
    """Return (start, end) times of speech on one channel.

    Pauses shorter than `max_gap` stay inside a segment, so a breath does not end a turn.
    The threshold follows the channel's own loudness and noise floor.
    """
    size = int(rate * FRAME_SECONDS)
    count = len(samples) // size
    if count == 0:
        return []
    level = np.sqrt((samples[: count * size].reshape(count, size) ** 2).mean(axis=1))
    loud = float(np.percentile(level, 99))
    if loud < 1e-3:
        return []
    floor = float(np.percentile(level, 10))
    active = np.flatnonzero(level > max(loud * 0.05, floor * 3))

    segments: list[list[float]] = []
    for i in active:
        start, end = i * FRAME_SECONDS, (i + 1) * FRAME_SECONDS
        if segments and start - segments[-1][1] <= max_gap:
            segments[-1][1] = end
        else:
            segments.append([start, end])
    return [(a, b) for a, b in segments if b - a >= min_length]


def call_from_recording(path: Path, transcript: Call) -> Call:
    """Keep the transcript's words but take every time from the audio itself."""
    samples, rate = read_wav(path)
    if samples.shape[1] != 2:
        raise ValueError(f"{path}: expected the caller and the agent on separate channels")
    turns = []
    for channel, speaker in enumerate(("caller", "agent")):
        heard: dict[Turn, list[float]] = {}
        for start, end in speech_segments(samples[:, channel], rate):
            best = max(
                transcript.by(speaker),
                key=lambda t: min(t.end, end) - max(t.start, start),
                default=None,
            )
            if best is None:
                continue
            span = heard.setdefault(best, [start, end])
            span[1] = end
        turns += [Turn(speaker, a, b, t.text) for t, (a, b) in heard.items()]
    return Call(transcript.id, transcript.version, sorted(turns, key=lambda t: t.start))
