"""Read finished calls from Retell into the common format."""

import json
import os
import urllib.request
from collections.abc import Iterator
from pathlib import Path

from voice_core import Call, Turn
from voice_measure import read_wav, speech_segments

API = "https://api.retellai.com"
CALLER_PAUSE = 1.0  # seconds without a word before the caller's turn is over


def request(path: str, body: dict | None = None) -> dict:
    headers = {
        "Authorization": f"Bearer {os.environ['RETELL_API_KEY']}",
        "Content-Type": "application/json",
    }
    data = None if body is None else json.dumps(body).encode()
    with urllib.request.urlopen(
        urllib.request.Request(API + path, data, headers), timeout=60
    ) as response:
        return json.load(response)


def list_calls() -> Iterator[dict]:
    body: dict = {"limit": 1000}
    while True:
        page = request("/v3/list-calls", body)
        yield from page["items"]
        if not page.get("has_more"):
            return
        body["pagination_key"] = page["pagination_key"]


def download(call_id: str, folder: Path) -> None:
    """Save the call's details and its recording, if there is one."""
    details = request(f"/v2/get-call/{call_id}")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{call_id}.json").write_text(json.dumps(details, ensure_ascii=False))
    if url := details.get("recording_multi_channel_url"):
        with urllib.request.urlopen(url, timeout=60) as response:
            (folder / f"{call_id}.wav").write_bytes(response.read())


def words(details: dict, role: str) -> list[dict]:
    """Words with a real position. Retell gives unclear audio a start of -1."""
    found = [
        w
        for turn in details.get("transcript_object") or []
        if turn["role"] == role
        for w in turn.get("words") or []
        if w["start"] >= 0
    ]
    return sorted(found, key=lambda w: w["start"])


def caller_turns(details: dict) -> list[Turn]:
    """Use word times, because room noise on a caller's microphone can look like speech."""
    groups: list[list[dict]] = []
    for word in words(details, "user"):
        if groups and word["start"] - groups[-1][-1]["end"] <= CALLER_PAUSE:
            groups[-1].append(word)
        else:
            groups.append([word])
    return [
        Turn("caller", g[0]["start"], g[-1]["end"], "".join(w["word"] for w in g).strip())
        for g in groups
    ]


def agent_turns(details: dict, recording: Path) -> list[Turn]:
    """Use the audio, because the agent's channel has no background noise."""
    samples, rate = read_wav(recording)
    spoken = words(details, "agent")
    turns = []
    for start, end in speech_segments(samples[:, 1], rate, max_gap=0.8):
        text = "".join(
            w["word"] for w in spoken if start - 0.3 <= (w["start"] + w["end"]) / 2 <= end + 0.3
        )
        turns.append(Turn("agent", start, end, text.strip()))
    return turns


def to_call(details: dict, recording: Path) -> Call:
    turns = caller_turns(details) + agent_turns(details, recording)
    version = f"{details['agent_name']} v{details['agent_version']}"
    return Call(details["call_id"], version, sorted(turns, key=lambda t: t.start))
