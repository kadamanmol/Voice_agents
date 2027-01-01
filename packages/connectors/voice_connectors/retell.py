"""Read agents and calls from Retell, and make the changes a business approved."""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from pathlib import Path

from voice_core import Call, Turn
from voice_measure import read_wav, speech_segments

API = "https://api.retellai.com"
EARLY_HANGUP = 10  # seconds
NOT_A_CONVERSATION = {"voicemail_reached", "ivr_reached", "error_user_not_joined"}
CALLER_PAUSE = 1.0  # seconds without a word before the caller's turn is over


class RetellError(Exception):
    """The message can be shown to the person using the app."""


class Retell:
    """One business's Retell account."""

    def __init__(self, key: str) -> None:
        self.key = key

    def request(self, path: str, body: dict | None = None, method: str | None = None) -> dict:
        headers = {
            "Authorization": f"Bearer {self.key}",
            "Content-Type": "application/json",
            "User-Agent": "voice-agents",
        }
        data = None if body is None else json.dumps(body).encode()
        try:
            with urllib.request.urlopen(
                urllib.request.Request(API + path, data, headers, method=method), timeout=60
            ) as response:
                return json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise RetellError("Retell did not accept the API key.") from error
            try:
                reason = json.loads(error.read()).get("message", "")
            except (ValueError, AttributeError):
                reason = ""
            raise RetellError(f"Retell refused the request. {reason}".strip()) from error
        except OSError as error:
            raise RetellError("Retell could not be reached. Try again in a minute.") from error

    def pages(self, path: str, body: dict | None = None) -> Iterator[dict]:
        """Every item of a Retell list that is paged through the address."""
        query = "?limit=1000"
        while True:
            page = self.request(path + query, body)
            yield from page["items"]
            if not page.get("has_more"):
                return
            query = f"?limit=1000&pagination_key={page['pagination_key']}"

    def list_agents(self) -> list[dict]:
        return [
            {"id": a["agent_id"], "name": a["agent_name"] or "Unnamed agent"}
            for a in self.pages("/v2/list-agents", {})
            if a.get("channel", "voice") == "voice"
        ]

    def read_agent(self, agent_id: str, version: int | str = "latest") -> tuple[dict, dict | None]:
        """The agent's settings, and its script when it is a single prompt."""
        agent = self.request(f"/get-agent/{agent_id}?version={version}")
        engine = agent["response_engine"]
        if engine["type"] != "retell-llm":
            return agent, None
        return agent, self.request(
            f"/get-retell-llm/{engine['llm_id']}?version={engine['version']}"
        )

    def create_agent(self, agent: dict, llm: dict) -> str:
        """Create an agent and its script. No phone number points to it."""
        llm_id = self.request("/create-retell-llm", llm)["llm_id"]
        engine = {"type": "retell-llm", "llm_id": llm_id}
        try:
            return self.request("/create-agent", agent | {"response_engine": engine})["agent_id"]
        except RetellError:
            self.request(f"/delete-retell-llm/{llm_id}", method="DELETE")
            raise

    def create_version(self, agent_id: str, base: int, agent: dict, llm: dict) -> int:
        """Copy a version and change the copy. No call uses it unless something points to it."""
        version = self.request(f"/create-agent-version/{agent_id}", {"base_version": base})[
            "version"
        ]
        try:
            if agent:
                self.request(f"/update-agent/{agent_id}?version={version}", agent, "PATCH")
            if llm:
                engine = self.request(f"/get-agent/{agent_id}?version={version}")["response_engine"]
                path = f"/update-retell-llm/{engine['llm_id']}?version={engine['version']}"
                self.request(path, llm, "PATCH")
        except RetellError:
            self.delete_version(agent_id, version)
            raise
        return version

    def delete_version(self, agent_id: str, version: int) -> None:
        self.request(f"/delete-agent-version/{agent_id}?version={version}", method="DELETE")

    def numbers(self) -> list[dict]:
        return list(self.pages("/v2/list-phone-numbers"))

    def read_number(self, number: str) -> dict:
        return self.request(f"/get-phone-number/{urllib.parse.quote(number, safe='')}")

    def update_number(self, number: str, bindings: dict) -> None:
        self.request(
            f"/update-phone-number/{urllib.parse.quote(number, safe='')}", bindings, "PATCH"
        )

    def follows_newest(self, agent_id: str, reference: int | str) -> bool:
        """Whether this reference starts using a version the moment the version is created."""
        if isinstance(reference, int) or reference == "latest_published":
            return False
        if reference == "latest":
            return True
        # A tag that is not assigned to a version falls back to the newest one.
        tag = self.request(f"/get-agent-root/{agent_id}")["tags"].get(reference) or {}
        return tag.get("version") is None

    def recent_calls(self, agent_id: str, days: int = 30, limit: int = 100) -> list[dict]:
        since = int((time.time() - days * 86400) * 1000)
        found = self.request(
            "/v3/list-calls",
            {
                "limit": limit,
                "filter_criteria": {
                    "agent": [{"agent_id": agent_id}],
                    "call_status": {"type": "enum", "op": "in", "value": ["ended"]},
                    "start_timestamp": {"type": "number", "op": "ge", "value": since},
                },
            },
        )["items"]
        return [
            {
                "platform_id": c["call_id"],
                "agent_id": agent_id,
                "version": c["agent_version"],
                "phone": c["call_type"] == "phone_call",
                "early_hangup": c.get("disconnection_reason") == "user_hangup"
                and c["duration_ms"] < EARLY_HANGUP * 1000,
                "ended_at": c["end_timestamp"] / 1000,
                "duration": c["duration_ms"] / 1000,
                "answers": answers(c),
            }
            for c in found
            if c.get("disconnection_reason") not in NOT_A_CONVERSATION
            # Retell adds what the caller asked for a little after the call ends.
            and (c.get("call_analysis") or c["end_timestamp"] / 1000 < time.time() - 600)
        ]

    def list_calls(self) -> Iterator[dict]:
        body: dict = {"limit": 1000}
        while True:
            page = self.request("/v3/list-calls", body)
            yield from page["items"]
            if not page.get("has_more"):
                return
            body["pagination_key"] = page["pagination_key"]

    def download(self, call_id: str, folder: Path) -> None:
        """Save the call's details and its recording, if there is one."""
        details = self.request(f"/v2/get-call/{call_id}")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{call_id}.json").write_text(json.dumps(details, ensure_ascii=False))
        if url := details.get("recording_multi_channel_url"):
            with urllib.request.urlopen(url, timeout=60) as response:
                (folder / f"{call_id}.wav").write_bytes(response.read())


def answers(details: dict) -> dict[str, str]:
    """What the caller asked for, as Retell understood it."""
    analysis = details.get("call_analysis") or {}
    found = {
        name.replace("_", " ").capitalize(): str(value)
        for name, value in (analysis.get("custom_analysis_data") or {}).items()
        if value not in (None, "")
    }
    if found and details.get("from_number"):
        found["Called from"] = details["from_number"]
    if summary := analysis.get("call_summary"):
        found["Summary"] = summary
    return found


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
