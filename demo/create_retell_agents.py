"""Create the demo agents on Retell. Prints what it would send unless --create is given.

    RETELL_API_KEY=... python demo/create_retell_agents.py --create

Agents that already exist by name are left alone. Creating an agent makes no phone calls.
"""

import argparse
import json
import os
import urllib.request
from pathlib import Path

API = "https://api.retellai.com"
AGENTS = Path(__file__).parent / "agents"


def load_agents() -> dict[str, dict]:
    return {
        p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(AGENTS.glob("*.json"))
    }


def post(path: str, body: dict, key: str) -> dict:
    request = urllib.request.Request(
        API + path,
        json.dumps(body).encode(),
        {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def list_agents(key: str) -> list[dict]:
    agents, query = [], "?limit=1000"
    while True:
        page = post("/v2/list-agents" + query, {}, key)
        agents += page["items"]
        if not page.get("has_more"):
            return agents
        query = f"?limit=1000&pagination_key={page['pagination_key']}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()

    if not args.create:
        print(json.dumps(load_agents(), ensure_ascii=False, indent=2))
        return

    key = os.environ["RETELL_API_KEY"]
    existing = {a["agent_name"]: a["agent_id"] for a in list_agents(key)}
    for name, config in load_agents().items():
        if found := existing.get(config["agent"]["agent_name"]):
            print(name, found, "already exists")
            continue
        llm = post("/create-retell-llm", config["llm"], key)
        engine = {"type": "retell-llm", "llm_id": llm["llm_id"]}
        agent = post("/create-agent", config["agent"] | {"response_engine": engine}, key)
        print(name, agent["agent_id"])


if __name__ == "__main__":
    main()
