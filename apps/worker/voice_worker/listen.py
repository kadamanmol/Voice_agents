"""Find who spoke when and write down the words, on this computer. Nothing is sent anywhere."""

import os
import re
from pathlib import Path
from typing import Protocol

import numpy as np
import sherpa_onnx
from voice_core import Call, Turn
from voice_measure import read_wav

RATE = 16000
LONGEST = 28.0  # seconds the speech model can take at once
SAME_TURN = 0.8  # a shorter pause does not end a turn
# 0.7 came closest to Retell's word timings on noisy live calls. Lower values marked room noise.
CERTAINTY = 0.7
NO_WORDS = re.compile(r"^\W*$|^\s*[\[(].*[\])]\s*$")  # empty, or a note such as [inaudible]
UNCLEAR = "[unclear]"

Spans = list[tuple[float, float]]


class Listener(Protocol):
    def spans(self, samples: np.ndarray) -> Spans: ...
    def text(self, samples: np.ndarray) -> str: ...


class LocalListener:
    """Silero finds the speech and Whisper writes it down."""

    def __init__(self, language: str) -> None:
        models = Path(os.environ["MODELS_DIR"])
        self.detector = sherpa_onnx.VadModelConfig()
        self.detector.sample_rate = RATE
        self.detector.silero_vad.model = str(models / "silero_vad.onnx")
        self.detector.silero_vad.threshold = CERTAINTY
        self.detector.silero_vad.min_speech_duration = 0.1
        self.detector.silero_vad.min_silence_duration = 0.5
        self.detector.silero_vad.max_speech_duration = LONGEST
        whisper = models / "sherpa-onnx-whisper-small"
        self.recognizer = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=str(whisper / "small-encoder.int8.onnx"),
            decoder=str(whisper / "small-decoder.int8.onnx"),
            tokens=str(whisper / "small-tokens.txt"),
            language=language,
            num_threads=min(4, os.cpu_count() or 1),
        )

    def spans(self, samples: np.ndarray) -> Spans:
        vad = sherpa_onnx.VoiceActivityDetector(self.detector, buffer_size_in_seconds=60)
        found = []

        def collect() -> None:
            while not vad.empty():
                start = vad.front.start
                found.append((start / RATE, (start + len(vad.front.samples)) / RATE))
                vad.pop()

        step = self.detector.silero_vad.window_size
        for at in range(0, len(samples), step):
            vad.accept_waveform(samples[at : at + step])
            collect()
        vad.flush()
        collect()
        return found

    def text(self, samples: np.ndarray) -> str:
        parts = []
        for at in range(0, len(samples), int(LONGEST * RATE)):
            stream = self.recognizer.create_stream()
            # Half a second of silence helps the model finish short answers.
            piece = np.concatenate([samples[at : at + int(LONGEST * RATE)], np.zeros(RATE // 2)])
            stream.set_option("max_tokens_per_second", "30")  # Hindi needs more than the default
            stream.accept_waveform(RATE, piece.astype(np.float32))
            self.recognizer.decode_stream(stream)
            parts.append(stream.result.text.strip())
        return " ".join(parts).strip()


def join(spans: Spans) -> Spans:
    turns: Spans = []
    for start, end in spans:
        if turns and start - turns[-1][1] <= SAME_TURN:
            turns[-1] = (turns[-1][0], end)
        else:
            turns.append((start, end))
    return turns


def to_call(
    call_id: str, name: str, recording: Path, agent_channel: int, listener: Listener
) -> Call:
    samples, _ = read_wav(recording)
    turns = []
    for channel in (0, 1):
        speaker = "agent" if channel == agent_channel else "caller"
        for start, end in join(listener.spans(samples[:, channel])):
            clip = samples[max(0, int((start - 0.1) * RATE)) : int((end + 0.1) * RATE), channel]
            words = listener.text(clip)
            # Keep speech we cannot read. Dropping it would report a silence that never happened.
            turns.append(Turn(speaker, start, end, UNCLEAR if NO_WORDS.match(words) else words))
    return Call(call_id, name, sorted(turns, key=lambda t: t.start))
