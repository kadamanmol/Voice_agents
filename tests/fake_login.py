"""A small OpenID Connect login service for tests. It signs in whoever `next_person` names.

python tests/fake_login.py     runs it on port 9100 and asks for an email address
"""

import base64
import hashlib
import threading
import time
from urllib.parse import urlencode

import uvicorn
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from joserfc import jwt
from joserfc.jwk import KeySet, RSAKey

CLIENT, SECRET = "test-client", "test-secret"


def build(issuer: str) -> FastAPI:
    app = FastAPI()
    key = RSAKey.generate_key(2048, {"kid": "1"})
    codes: dict[str, dict] = {}
    app.state.next_person = None
    app.state.change = {}  # claims to spoil on purpose
    app.state.key = key

    @app.get("/.well-known/openid-configuration")
    def metadata():
        return {
            "issuer": issuer,
            "authorization_endpoint": f"{issuer}/authorize",
            "token_endpoint": f"{issuer}/token",
            "jwks_uri": f"{issuer}/keys",
            "id_token_signing_alg_values_supported": ["RS256"],
        }

    @app.get("/keys")
    def keys():
        return KeySet([key]).as_dict(private=False)

    @app.get("/authorize")
    def authorize(request: Request, email: str | None = None):
        query = dict(request.query_params)
        person = app.state.next_person
        if email:
            person = {"sub": email, "email": email, "name": email.split("@")[0].title()}
            person["email_verified"] = True
        if not person:
            fields = "".join(
                f'<input type="hidden" name="{k}" value="{v}">' for k, v in query.items()
            )
            return HTMLResponse(
                f'<form>{fields}<input name="email"><button>Sign in</button></form>'
            )
        code = f"code-{len(codes)}"
        codes[code] = {"person": person, "query": query}
        back = urlencode({"code": code, "state": query["state"]})
        return RedirectResponse(f"{query['redirect_uri']}?{back}")

    @app.post("/token")
    def token(request: Request, code: str = Form(), code_verifier: str = Form()):
        given = request.headers.get("authorization", "")
        if given != "Basic " + base64.b64encode(f"{CLIENT}:{SECRET}".encode()).decode():
            raise HTTPException(401)
        found = codes.pop(code)
        digest = hashlib.sha256(code_verifier.encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
        if challenge != found["query"]["code_challenge"]:
            raise HTTPException(400)
        now = int(time.time())
        claims = {"iss": issuer, "aud": CLIENT, "iat": now, "exp": now + 60}
        claims |= {"nonce": found["query"]["nonce"]} | found["person"] | app.state.change
        signed = jwt.encode({"alg": "RS256", "kid": "1"}, claims, app.state.key)
        return {"access_token": "x", "token_type": "Bearer", "id_token": signed}

    return app


def run(port: int) -> tuple[FastAPI, uvicorn.Server]:
    app = build(f"http://127.0.0.1:{port}")
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.02)
    return app, server


if __name__ == "__main__":
    uvicorn.run(build("http://127.0.0.1:9100"), port=9100)
