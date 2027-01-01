"""Receives recordings and returns reports.

There is no login yet, so run it only on your own computer.
"""

import shutil
from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal
from uuid import UUID, uuid4

import psycopg
import voice_store as store
from fastapi import Depends, FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

MAX_BYTES = 100 * 1024 * 1024
BUSINESS = "Local"  # replaced by the signed-in business once there is a login


@asynccontextmanager
async def lifespan(_: FastAPI):
    with store.connect() as db:
        store.prepare(db)
        store.business(db, BUSINESS)
    yield


app = FastAPI(title="Voice agents", lifespan=lifespan)


def database() -> Iterator[psycopg.Connection]:
    with store.connect() as db:
        yield db


Db = Annotated[psycopg.Connection, Depends(database)]


def current_business(db: Db) -> UUID:
    return store.business(db, BUSINESS)


Business = Annotated[UUID, Depends(current_business)]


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
def audio(found: Found) -> FileResponse:
    path = store.wav_path(found["id"])
    if not path.exists():
        raise HTTPException(404, "The recording is not ready.")
    return FileResponse(path, media_type="audio/wav")


@app.delete("/api/calls/{call_id}", status_code=204)
def delete(db: Db, business: Business, found: Found) -> None:
    store.delete_call(db, business, found["id"])
