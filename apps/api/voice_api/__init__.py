"""Receives recordings and returns reports."""

import hashlib
import os
import shutil
from contextlib import asynccontextmanager
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import voice_store as store
from fastapi import Depends, FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from voice_connectors.retell import RetellError
from voice_release import ReleaseError
from voice_store import accounts
from voice_store.agents import log

from voice_api import account, agents, login, setup
from voice_api.access import AnyMember, Business, Db, public_url, secure

MAX_BYTES = 100 * 1024 * 1024


@asynccontextmanager
async def lifespan(_: FastAPI):
    login.check_settings()
    with store.connect() as db:
        store.prepare(db)
        if accounts.local_mode():
            accounts.prepare_local(db)
    yield


app = FastAPI(title="Voice agents", lifespan=lifespan)
for part in (login, account, agents, setup):
    app.include_router(part.router)

# Holds only the short-lived state of a sign-in that has started. Signed, not readable as a login.
app.add_middleware(
    SessionMiddleware,
    secret_key=hashlib.sha256(b"sign-in" + os.environ.get("SECRET_KEY", "").encode()).hexdigest(),
    session_cookie="sign_in",
    max_age=600,
    https_only=secure(),
)
# The web app passes requests on from its own address.
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1", urlsplit(public_url()).hostname],
)


@app.middleware("http")
async def own_pages_only(request: Request, call_next):
    """Another website must not be able to act with a signed-in person's browser."""
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        site = request.headers.get("sec-fetch-site")
        if site in ("cross-site", "same-site") or (origin and origin not in own_origins()):
            return JSONResponse({"detail": "This request came from another website."}, 403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


def own_origins() -> set[str]:
    local = {"http://127.0.0.1:3000", "http://localhost:3000"}
    return {public_url()} | (local if accounts.local_mode() else set())


@app.exception_handler(ReleaseError)
def refused(_: Request, error: ReleaseError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 409)


@app.exception_handler(RetellError)
def platform_failed(_: Request, error: RetellError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 502)


@app.post("/api/calls", status_code=201)
def upload(
    db: Db,
    business: Business,
    file: UploadFile,
    agent_side: Annotated[Literal["left", "right"], Form()],
    language: Annotated[Literal["en", "hi"], Form()],
) -> dict:
    if not file.size:
        raise HTTPException(400, "This file is empty.")
    if file.size > MAX_BYTES:
        raise HTTPException(413, "This file is larger than 100 MB.")
    call_id = uuid4()
    with store.upload_path(call_id).open("wb") as out:
        shutil.copyfileobj(file.file, out)
    name = (file.filename or "Recording")[:200]
    return store.add_call(db, business, call_id, name, int(agent_side == "right"), language)


@app.get("/api/calls")
def calls(db: Db, business: Business) -> list[dict]:
    return store.list_calls(db, business)


def find(db: Db, business: Business, call_id: UUID) -> dict:
    if call := store.get_call(db, business, call_id):
        return call
    raise HTTPException(404, "This call does not exist.")


Found = Annotated[dict, Depends(find)]


@app.get("/api/calls/{call_id}")
def call(found: Found) -> dict:
    return found


@app.get("/api/calls/{call_id}/audio")
def audio(request: Request, db: Db, member: AnyMember, found: Found) -> FileResponse:
    path = store.wav_path(found["id"])
    if not path.exists():
        raise HTTPException(404, "The recording is not ready.")
    # A player asks for the file in parts. Record only the first.
    if request.headers.get("range", "bytes=0-").startswith("bytes=0-"):
        log(db, member.business, None, member.who, f"Opened the recording {found['name']}.")
    return FileResponse(path, media_type="audio/wav")


@app.delete("/api/calls/{call_id}", status_code=204)
def delete(db: Db, business: Business, found: Found) -> None:
    store.delete_call(db, business, found["id"])
