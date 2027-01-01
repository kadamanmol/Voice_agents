"""Calls read from a voice platform, releases, and the record of who did what."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import psycopg
from psycopg.types.json import Json, Jsonb


def add_platform_calls(db: psycopg.Connection, business_id: UUID, calls: list[dict]) -> int:
    """Queue calls for scoring. Calls that are already here, or were deleted, are skipped."""
    added = 0
    for call in calls:
        added += db.execute(
            """INSERT INTO call (business_id, name, agent_channel, language, platform_id, agent_id,
                                 version, phone, early_hangup, answers, created_at, delete_after)
               SELECT %(business)s, %(platform_id)s, 1, 'en', %(platform_id)s, %(agent_id)s,
                      %(version)s, %(phone)s, %(early_hangup)s, %(answers)s, to_timestamp(%(ended_at)s),
                      to_timestamp(%(ended_at)s) + interval '30 days'
               WHERE NOT EXISTS (SELECT 1 FROM deleted_call
                                 WHERE business_id = %(business)s AND platform_id = %(platform_id)s)
               ON CONFLICT (business_id, platform_id) DO NOTHING""",
            call | {"business": business_id, "answers": Json(call["answers"])},
        ).rowcount
    return added


def agent_calls(
    db: psycopg.Connection, business_id: UUID, agent_id: str, *, phone_only: bool = False
) -> list[dict]:
    return db.execute(
        """SELECT id, version, phone, early_hangup, status, created_at, report->'metrics' AS metrics
           FROM call WHERE business_id = %s AND agent_id = %s AND (phone OR NOT %s)
           ORDER BY created_at DESC""",
        (business_id, agent_id, phone_only),
    ).fetchall()


def add_release(
    db: psycopg.Connection,
    business_id: UUID,
    agent_id: str,
    old: int | None,
    new: int,
    changes: list[dict],
    fingerprint: str,
) -> UUID:
    return db.execute(
        """INSERT INTO release (business_id, agent_id, old_version, new_version, changes, fingerprint)
           VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
        (business_id, agent_id, old, new, Jsonb(changes), fingerprint),
    ).fetchone()["id"]


def get_release(db: psycopg.Connection, business_id: UUID, release_id: UUID) -> dict | None:
    return db.execute(
        "SELECT * FROM release WHERE business_id = %s AND id = %s", (business_id, release_id)
    ).fetchone()


def latest_release(db: psycopg.Connection, business_id: UUID, agent_id: str) -> dict | None:
    return db.execute(
        """SELECT * FROM release WHERE business_id = %s AND agent_id = %s
           ORDER BY created_at DESC LIMIT 1""",
        (business_id, agent_id),
    ).fetchone()


def watched_releases(db: psycopg.Connection) -> list[dict]:
    """The newest release of every agent that takes calls because of us."""
    return db.execute(
        """SELECT * FROM (
             SELECT DISTINCT ON (business_id, agent_id) * FROM release
             ORDER BY business_id, agent_id, created_at DESC
           ) newest WHERE status IN ('live', 'finished')"""
    ).fetchall()


def requests(db: psycopg.Connection, business_id: UUID) -> list[dict]:
    """Calls in which someone asked the team for something. Open ones first, then newest."""
    return db.execute(
        """SELECT id, agent_id, answers, phone, created_at, handled_by, handled_at FROM call
           WHERE business_id = %s AND answers::jsonb - 'Summary' - 'Called from' <> '{}'
           ORDER BY handled_at IS NOT NULL, created_at DESC LIMIT 200""",
        (business_id,),
    ).fetchall()


def handle_request(
    db: psycopg.Connection, business_id: UUID, call_id: UUID, who: str | None
) -> bool:
    """Mark a request as dealt with by someone, or open it again with None."""
    return bool(
        db.execute(
            """UPDATE call SET handled_by = %(who)s,
                 handled_at = CASE WHEN %(who)s::text IS NULL THEN NULL ELSE now() END
               WHERE business_id = %(business)s AND id = %(call)s AND answers IS NOT NULL""",
            {"who": who, "business": business_id, "call": call_id},
        ).rowcount
    )


def live_releases(db: psycopg.Connection) -> list[dict]:
    return db.execute("SELECT * FROM release WHERE status = 'live'").fetchall()


def approve_release(db: psycopg.Connection, release_id: UUID, name: str) -> None:
    db.execute(
        """UPDATE release SET status = 'approved', approved_by = %s, approved_at = now()
           WHERE id = %s""",
        (name, release_id),
    )


def save_release(db: psycopg.Connection, release_id: UUID, status: str, numbers: dict) -> None:
    db.execute(
        "UPDATE release SET status = %s, numbers = %s WHERE id = %s",
        (status, Jsonb(numbers), release_id),
    )


def log(
    db: psycopg.Connection, business_id: UUID, agent_id: str | None, who: str, what: str
) -> None:
    db.execute(
        "INSERT INTO action (business_id, agent_id, who, what) VALUES (%s, %s, %s, %s)",
        (business_id, agent_id, who, what),
    )


def actions(db: psycopg.Connection, business_id: UUID, agent_id: str) -> list[dict]:
    return db.execute(
        """SELECT who, what, at FROM action WHERE business_id = %s AND agent_id = %s
           ORDER BY id DESC LIMIT 50""",
        (business_id, agent_id),
    ).fetchall()


def account_actions(db: psycopg.Connection, business_id: UUID) -> list[dict]:
    """Everything that is not about one agent, such as people, keys and playback."""
    return db.execute(
        """SELECT who, what, at FROM action WHERE business_id = %s AND agent_id IS NULL
           ORDER BY id DESC LIMIT 100""",
        (business_id,),
    ).fetchall()


@contextmanager
def one_at_a_time(db: psycopg.Connection, agent_id: str) -> Iterator[None]:
    """Stop the app and the worker from changing the same agent at once."""
    db.execute("SELECT pg_advisory_lock(hashtextextended(%s, 0))", (agent_id,))
    try:
        yield
    finally:
        db.execute("SELECT pg_advisory_unlock(hashtextextended(%s, 0))", (agent_id,))
