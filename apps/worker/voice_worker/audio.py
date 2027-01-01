"""Turn any uploaded recording into a two-channel WAV, or explain why it cannot be used."""

import json
import subprocess
from pathlib import Path

import numpy as np
from voice_measure import read_wav

from voice_worker.listen import RATE

MAX_SECONDS = 30 * 60
FORMATS = "wav,mp3,mov,mp4,m4a,ogg,flac,matroska,webm,aac"
SAFE_INPUT = ["-protocol_whitelist", "file", "-format_whitelist", FORMATS]
NEED_SEPARATE = (
    "This recording mixes both people together. Export it with the caller and the agent on "
    "separate channels, often called stereo, dual-channel or multi-channel."
)


class Unusable(Exception):
    """The message is shown to the person who uploaded the file."""


def convert(source: Path, target: Path) -> None:
    probe = subprocess.run(
        ["ffprobe", "-v", "error", *SAFE_INPUT, "-select_streams", "a:0"]
        + ["-show_entries", "stream=channels:format=duration", "-of", "json", str(source)],
        check=False,
        capture_output=True,
        timeout=60,
    )
    found = json.loads(probe.stdout or "{}")
    if probe.returncode or not found.get("streams"):
        raise Unusable("This file is not a recording we can read. Try WAV or MP3.")
    if float(found["format"].get("duration", 0)) > MAX_SECONDS:
        raise Unusable("This recording is longer than 30 minutes.")
    if found["streams"][0]["channels"] != 2:
        raise Unusable(NEED_SEPARATE)
    done = subprocess.run(
        ["ffmpeg", "-v", "error", "-y", *SAFE_INPUT, "-i", str(source), "-map", "0:a:0"]
        + ["-t", str(MAX_SECONDS), "-ar", str(RATE), "-c:a", "pcm_s16le", "-f", "wav", str(target)],
        check=False,
        capture_output=True,
        timeout=300,
    )
    if done.returncode:
        raise Unusable("This recording is damaged or incomplete.")
    check_separate(target)


def check_separate(path: Path) -> None:
    samples, _ = read_wav(path)
    left, right = samples[:, 0], samples[:, 1]
    if min(left.std(), right.std()) < 1e-4:
        raise Unusable("One side of this recording is silent, so there is nobody to compare.")
    if np.corrcoef(left, right)[0, 1] > 0.9:
        raise Unusable(NEED_SEPARATE)
