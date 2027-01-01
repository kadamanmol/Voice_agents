# Demo

A dental booking call in two versions, one deliberately robotic and one improved, in English and Hinglish.

| Path | What it is |
| --- | --- |
| `calls/` | Written scripts for four acted calls, including every pause |
| `make_calls.py` | Records the scripts and scores the recordings |
| `agents/` | Prompts and settings for four live agents on Retell |
| `create_retell_agents.py` | Creates those agents. Run on 1 January 2027, and the saved settings match these files. |
| `score_live_calls.py` | Downloads the agents' calls and scores them |
| `results.md` | What the live calls showed |

The acted calls show what the differences sound like, and check that the scoring finds problems we put there on purpose. They do not show how a live agent performs. That needs the Retell agents.

## Create the live agents

```sh
RETELL_API_KEY=... python demo/create_retell_agents.py --create
```

Each pair shares one voice and one language model, so only the script and turn-taking settings differ. Agents that already exist by name are skipped.

## Record the calls

```sh
uv venv && uv pip install -e '.[demo,dev]'
curl -LO https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
curl -LO https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
.venv/bin/python demo/make_calls.py --model kokoro-v1.0.onnx --voices voices-v1.0.bin
```

Both versions use the same voices, so the voice is not what makes the difference. The free Hindi voice is unclear on some words. Choose a better one before judging Hinglish.

| Measured from the recordings | English before | English after | Hinglish before | Hinglish after |
| --- | --- | --- | --- | --- |
| Middle reply delay | 2.73 s | 0.80 s | 2.78 s | 0.82 s |
| Talked over the caller | 1 | 0 | 1 | 0 |
| Stopped for "okay" or "haan" | 1 | 0 | 1 | 0 |
| Stock phrases | 6 | 0 | 5 | 0 |

We wrote these differences into the scripts, so they are not evidence that the fix works.
