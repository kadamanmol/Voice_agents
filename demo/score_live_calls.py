"""Download the demo agents' calls from Retell and score each one.

RETELL_API_KEY=... python demo/score_live_calls.py
"""

import json
import os
from pathlib import Path

from voice_connectors.retell import Retell, to_call
from voice_measure import score

FOLDER = Path("recordings/live")


def main() -> None:
    account = Retell(os.environ["RETELL_API_KEY"])
    for item in account.list_calls():
        if not (item.get("agent_name") or "").startswith("Demo booking"):
            continue
        call_id = item["call_id"]
        recording = FOLDER / f"{call_id}.wav"
        if not recording.exists():
            account.download(call_id, FOLDER)
        if not recording.exists():
            print(f"\n{call_id}: no recording")
            continue
        details = json.loads((FOLDER / f"{call_id}.json").read_text())
        report = score(to_call(details, recording))
        print(f"\n{report.version}  {call_id}  {details['duration_ms'] / 1000:.0f} s")
        for name, value in report.metrics.items():
            print(f"  {name:32} {value}")
        for f in report.findings:
            print(f"    {f.start:6.1f} {f.kind:28} {f.evidence[:90]}")


if __name__ == "__main__":
    main()
