"""Create the demo agents on Retell. Prints what it would send unless --create is given.

    RETELL_API_KEY=... python demo/create_retell_agents.py --voice-id retell-Cimo --create

Not yet run against a live Retell account. Creating an agent makes no phone calls.
"""

import argparse
import json
import os
import urllib.request
from pathlib import Path

API = "https://api.retellai.com"
AGENTS = Path(__file__).parent / "agents"


def load_agents(voice_id: str) -> dict[str, dict]:
    """The same voice is used for every version, so that only timing and wording differ."""
    agents = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in AGENTS.glob("*.json")}
    for config in agents.values():
        config["agent"]["voice_id"] = voice_id
    return dict(sorted(agents.items()))


def post(path: str, body: dict, key: str) -> dict:
    request = urllib.request.Request(
        API + path,
        json.dumps(body).encode(),
        {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voice-id", required=True)
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()

    for name, config in load_agents(args.voice_id).items():
        if not args.create:
            print(name, json.dumps(config, ensure_ascii=False, indent=2))
            continue
        key = os.environ["RETELL_API_KEY"]
        llm = post("/create-retell-llm", config["llm"], key)
        engine = {"type": "retell-llm", "llm_id": llm["llm_id"]}
        agent = post("/create-agent", config["agent"] | {"response_engine": engine}, key)
        print(name, agent["agent_id"])


if __name__ == "__main__":
    main()
