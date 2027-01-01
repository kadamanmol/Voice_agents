"""Record the four demo calls and score them.

Both versions use the same voices, so any difference comes from timing and wording.
The pauses are written into the scripts. These are acted calls, not calls with a live agent.

    python demo/make_calls.py --model kokoro-v1.0.onnx --voices voices-v1.0.bin --out recordings
"""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from kokoro_onnx import Kokoro
from voice_measure import call_from_recording, score
from voice_practice import load_script, render

HERE = Path(__file__).parent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--voices", required=True)
    parser.add_argument("--out", type=Path, default=Path("recordings"))
    args = parser.parse_args()
    kokoro = Kokoro(args.model, args.voices)

    reports = []
    for path in sorted((HERE / "calls").glob("*.json")):
        data, lines = load_script(path)

        def speak(speaker: str, text: str, data: dict = data):
            return kokoro.create(text, voice=data["voices"][speaker], lang=data["language"])

        wav = args.out / f"{data['id']}.wav"
        written = render(data["id"], data["version"], lines, speak, wav)
        report = score(call_from_recording(wav, written))
        reports.append(asdict(report))
        print(f"\n{report.call_id}")
        for name, value in report.metrics.items():
            print(f"  {name:32} {value}")
        truth = score(written).metrics
        if truth != report.metrics:
            print("  from the script:", {k: v for k, v in truth.items() if v != report.metrics[k]})
    (args.out / "scores.json").write_text(json.dumps(reports, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
