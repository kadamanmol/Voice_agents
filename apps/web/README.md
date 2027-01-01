# Web app

- **Recordings:** upload calls, see the scores, and listen to each marked moment.
- **Agents:** score an agent's Retell calls, pick suggested changes, approve a new version, and release it step by step.
- **New agent:** fill in a form, check the script, and create an agent that takes requests for your team. After five good test calls, an owner approves it and picks the free phone number it answers.
- **Requests:** what callers asked for, and who on the team dealt with it.

## Run it on your computer

You need Python 3.12, Node 22, PostgreSQL 16 and ffmpeg. From the top folder of the repository:

```sh
python3.12 -m venv .venv && .venv/bin/pip install -e '.[api,worker]'
sh apps/worker/get_models.sh ~/voice-models
createdb voice
(cd apps/web && npm install && npm run build)

export LOCAL_MODE=1 DATABASE_URL=postgresql:///voice RECORDINGS_DIR=$HOME/voice-recordings MODELS_DIR=$HOME/voice-models
.venv/bin/uvicorn voice_api:app &
.venv/bin/python -m voice_worker &
(cd apps/web && npm start)
```

`LOCAL_MODE=1` means no login, so use it only on your own computer. To use the Agents page there, also set `RETELL_API_KEY` before you start the API and the worker. Never save the key in this repository.

Then open http://127.0.0.1:3000.

## Run it with a login

Leave out `LOCAL_MODE` and `RETELL_API_KEY`. Each business connects its own Retell account on the Account page. Set these for the API instead. The worker needs `SECRET_KEY` too.

| Setting | Value |
| --- | --- |
| `PUBLIC_URL` | The address people open, such as `https://app.example.com` |
| `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` | From any hosted login service that supports OpenID Connect. Allow the return address `PUBLIC_URL/api/auth/callback` |
| `SECRET_KEY` | Encrypts the Retell keys. Make one with `.venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. If you lose it, every business must connect Retell again |

To try the login without an account at a login service, run `.venv/bin/python tests/fake_login.py` and use `http://127.0.0.1:9100`, `test-client` and `test-secret`. It lets anyone in, so never use it online.
