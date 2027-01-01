# Web app

- **Recordings:** upload calls, see the scores, and listen to each marked moment.
- **Agents:** score an agent's Retell calls, pick suggested changes, approve a new version, and release it step by step.

## Run it on your computer

You need Python 3.12, Node 22, PostgreSQL 16 and ffmpeg. From the top folder of the repository:

```sh
python3.12 -m venv .venv && .venv/bin/pip install -e '.[api,worker]'
sh apps/worker/get_models.sh ~/voice-models
createdb voice
(cd apps/web && npm install && npm run build)

export DATABASE_URL=postgresql:///voice RECORDINGS_DIR=$HOME/voice-recordings MODELS_DIR=$HOME/voice-models
.venv/bin/uvicorn voice_api:app &
.venv/bin/python -m voice_worker &
(cd apps/web && npm start)
```

To use the Agents page, also set `RETELL_API_KEY` before you start the API and the worker. Never save the key in this repository.

Then open http://127.0.0.1:3000.
