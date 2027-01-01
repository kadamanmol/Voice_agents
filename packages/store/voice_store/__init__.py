"""Calls, reports and recordings. The call table is also the job queue."""

import os
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

PUBLIC = "id, name, language, status, problem, created_at, delete_after, agent_id, version"


def recordings() -> Path:
    return Path(os.environ.get("RECORDINGS_DIR", "recordings/uploads"))


def upload_path(call_id: UUID) -> Path:
    """The file as it was uploaded. Named by ID, never by the name the person gave it."""
    return recordings() / f"{call_id}.upload"


def wav_path(call_id: UUID) -> Path:
    return recordings() / f"{call_id}.wav"


def connect() -> psycopg.Connection:
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, autocommit=True)


def prepare(db: psycopg.Connection) -> None:
    db.execute((Path(__file__).parent / "schema.sql").read_text())
    recordings().mkdir(parents=True, exist_ok=True)


def business(db: psycopg.Connection, name: str) -> UUID:
    db.execute("INSERT INTO business (name) VALUES (%s) ON CONFLICT DO NOTHING", (name,))
    return db.execute("SELECT id FROM business WHERE name = %s", (name,)).fetchone()["id"]


def add_call(
    db: psycopg.Connection,
    business_id: UUID,
    call_id: UUID,
    name: str,
    agent_channel: int,
    language: str,
) -> dict:
    return db.execute(
        f"""INSERT INTO call (id, business_id, name, agent_channel, language)
            VALUES (%s, %s, %s, %s, %s) RETURNING {PUBLIC}""",
        (call_id, business_id, name, agent_channel, language),
    ).fetchone()


def list_calls(db: psycopg.Connection, business_id: UUID) -> list[dict]:
    return db.execute(
        f"""SELECT {PUBLIC}, report->'metrics' AS metrics FROM call
            WHERE business_id = %s AND agent_id IS NULL ORDER BY created_at DESC LIMIT 200""",
        (business_id,),
    ).fetchall()


def get_call(db: psycopg.Connection, business_id: UUID, call_id: UUID) -> dict | None:
    return db.execute(
        f"SELECT {PUBLIC}, report FROM call WHERE business_id = %s AND id = %s",
        (business_id, call_id),
    ).fetchone()


def delete_files(call_id: UUID) -> None:
    upload_path(call_id).unlink(missing_ok=True)
    wav_path(call_id).unlink(missing_ok=True)


def delete_call(db: psycopg.Connection, business_id: UUID, call_id: UUID) -> bool:
    gone = db.execute(
        "DELETE FROM call WHERE business_id = %s AND id = %s RETURNING platform_id",
        (business_id, call_id),
    ).fetchone()
    if gone:
        if gone["platform_id"]:
            db.execute(
                "INSERT INTO deleted_call VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (business_id, gone["platform_id"]),
            )
        delete_files(call_id)
    return bool(gone)


def delete_expired(db: psycopg.Connection) -> int:
    rows = db.execute("DELETE FROM call WHERE delete_after < now() RETURNING id").fetchall()
    for row in rows:
        delete_files(row["id"])
    return len(rows)


def take_job(db: psycopg.Connection) -> dict | None:
    """Claim the oldest waiting call. A call stuck for an hour is tried again."""
    return db.execute(
        """UPDATE call SET status = 'working', started_at = now() WHERE id = (
             SELECT id FROM call
             WHERE status = 'waiting'
                OR (status = 'working' AND started_at < now() - interval '1 hour')
             ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED
           ) RETURNING id, name, agent_channel, language, platform_id"""
    ).fetchone()


def finish(db: psycopg.Connection, call_id: UUID, report: dict) -> None:
    db.execute(
        "UPDATE call SET status = 'done', problem = NULL, report = %s WHERE id = %s",
        (Jsonb(report), call_id),
    )


def fail(db: psycopg.Connection, call_id: UUID, problem: str) -> None:
    db.execute("UPDATE call SET status = 'failed', problem = %s WHERE id = %s", (problem, call_id))
