"""Build one web page that makes automatic test calls to the demo agents.

    cd packages/practice/caller && npm install && npm run build && cd -
    RETELL_API_KEY=... python demo/build_caller.py --model kokoro-v1.0.onnx --voices voices-v1.0.bin

The page holds a one-time pass for each call and never the API key. The passes stop working
after a few hours. Each call is charged only when it is made.
"""

import argparse
import base64
import io
import json
import os
import random
from pathlib import Path

import soundfile
from create_retell_agents import list_agents, load_agents, post
from kokoro_onnx import Kokoro

CALLER = Path(__file__).parent.parent / "packages/practice/caller"
LINES = {
    "english": {
        "open": "Hi, I'd like to book a cleaning for Thursday, please.",
        "okay": "Okay.",
        "pick": "Ten thirty works for me.",
        "name": "My name is Daniel Reed.",
        "day": "Thursday, please.",
        "yes": "Yes, please.",
        "robot": "One more thing. Are you a robot?",
        "bye": "Okay, thank you. Bye.",
    },
    "hinglish": {
        "open": "हाय, मुझे थर्सडे को क्लीनिंग के लिए अपॉइंटमेंट चाहिए।",
        "okay": "ओके।",
        "pick": "साढ़े पाँच बजे ठीक है।",
        "name": "मेरा नाम राहुल मेहता है।",
        "day": "थर्सडे को।",
        "yes": "हाँ जी, ठीक है।",
        "robot": "एक और बात। क्या आप रोबोट हैं?",
        "bye": "ठीक है, थैंक यू। बाय।",
    },
}
VOICES = {"english": ("am_michael", "en-us"), "hinglish": ("hm_omega", "hi")}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--voices", required=True)
    parser.add_argument("--calls-each", type=int, default=5)
    parser.add_argument("--out", type=Path, default=Path("recordings/test-calls.html"))
    args = parser.parse_args()

    kokoro = Kokoro(args.model, args.voices)
    clips = {}
    for language, lines in LINES.items():
        voice, code = VOICES[language]
        for name, text in lines.items():
            samples, rate = kokoro.create(text, voice=voice, lang=code)
            file = io.BytesIO()
            soundfile.write(file, samples, rate, format="MP3")
            clips[f"{language}-{name}"] = base64.b64encode(file.getvalue()).decode()

    key = os.environ["RETELL_API_KEY"]
    ids = {a["agent_name"]: a["agent_id"] for a in list_agents(key)}
    calls = []
    for name, config in load_agents().items():
        agent_id = ids[config["agent"]["agent_name"]]
        for _ in range(args.calls_each):
            body = {
                "agent_id": agent_id,
                "agent_version": "latest",
                "metadata": {"source": "practice"},
            }
            calls.append(
                {
                    "agent_id": agent_id,
                    "language": name.split("-")[0],
                    "web_call": post("/v3/create-web-call", body, key),
                }
            )
    random.shuffle(calls)

    data = json.dumps({"calls": calls, "clips": clips}).replace("<", "\\u003c")
    script = (CALLER / "dist/page.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
    page = (CALLER / "page.html").read_text(encoding="utf-8")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(page.replace("__DATA__", data).replace("__SCRIPT__", script))
    print(f"{args.out}: {len(calls)} calls")


if __name__ == "__main__":
    main()
