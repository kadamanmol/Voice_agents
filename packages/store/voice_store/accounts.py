"""People, businesses, sign-ins and the encrypted keys of voice platforms."""

import hashlib
import json
import os
import secrets
from uuid import UUID

import psycopg
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from voice_connectors.retell import Retell, RetellError

LOCAL_BUSINESS = UUID(int=1)
SESSION_DAYS = 14
INVITATION_DAYS = 7


def local_mode() -> bool:
    """One person on their own computer, with no sign-in. Must be asked for by name."""
    return os.environ.get("LOCAL_MODE") == "1"


def prepare_local(db: psycopg.Connection) -> None:
    db.execute(
        "INSERT INTO business (id, name) VALUES (%s, 'Local') ON CONFLICT DO NOTHING",
        (LOCAL_BUSINESS,),
    )


# Platform keys


def cipher() -> MultiFernet:
    """SECRET_KEY may list several keys, newest first, so that the key can be replaced."""
    return MultiFernet([Fernet(k.strip()) for k in os.environ["SECRET_KEY"].split(",")])


def save_key(db: psycopg.Connection, business_id: UUID, key: str | None) -> None:
    secret = None
    if key:
        # The business's ID is sealed in, so a copied value is useless in another account.
        secret = cipher().encrypt(json.dumps([str(business_id), key]).encode()).decode()
    db.execute("UPDATE business SET retell_key = %s WHERE id = %s", (secret, business_id))


def has_key(db: psycopg.Connection, business_id: UUID) -> bool:
    if local_mode():
        return bool(os.environ.get("RETELL_API_KEY"))
    row = db.execute(
        "SELECT retell_key IS NOT NULL AS found FROM business WHERE id = %s", (business_id,)
    ).fetchone()
    return bool(row and row["found"])


def connection(db: psycopg.Connection, business_id: UUID) -> Retell:
    """This business's own Retell account."""
    if local_mode():
        if key := os.environ.get("RETELL_API_KEY"):
            return Retell(key)
        raise RetellError("Retell is not connected. Set RETELL_API_KEY and start the app again.")
    row = db.execute("SELECT retell_key FROM business WHERE id = %s", (business_id,)).fetchone()
    if not row or not row["retell_key"]:
        raise RetellError("Retell is not connected. An owner can connect it on the Account page.")
    try:
        owner, key = json.loads(cipher().decrypt(row["retell_key"].encode()))
    except InvalidToken as error:
        raise RetellError("The saved Retell key can no longer be read. Connect again.") from error
    if owner != str(business_id):
        raise RetellError("The saved Retell key belongs to another account.")
    return Retell(key)


# Sign-ins


def hashed(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def sign_in(
    db: psycopg.Connection, issuer: str, subject: str, name: str, email: str, verified: bool
) -> str:
    """Record the person and return a secret for their browser. Only its hash is stored."""
    user = db.execute(
        """INSERT INTO person (issuer, subject, name, email, email_verified)
           VALUES (%s, %s, %s, %s, %s)
           ON CONFLICT (issuer, subject) DO UPDATE
           SET name = excluded.name, email = excluded.email, email_verified = excluded.email_verified
           RETURNING id""",
        (issuer, subject, name, email.lower(), verified),
    ).fetchone()
    first = db.execute(
        "SELECT business_id FROM member WHERE person_id = %s ORDER BY joined_at LIMIT 1",
        (user["id"],),
    ).fetchone()
    token = secrets.token_urlsafe(32)
    db.execute(
        """INSERT INTO session (token_hash, person_id, business_id, expires_at)
           VALUES (%s, %s, %s, now() + make_interval(days => %s))""",
        (hashed(token), user["id"], first and first["business_id"], SESSION_DAYS),
    )
    return token


def read_session(db: psycopg.Connection, token: str) -> dict | None:
    """Who is signed in. Membership is read every time, so removing someone works at once."""
    return db.execute(
        """SELECT p.id, p.name, p.email, p.email_verified, m.business_id, m.role
           FROM session s JOIN person p ON p.id = s.person_id
           LEFT JOIN member m ON m.person_id = p.id AND m.business_id = s.business_id
           WHERE s.token_hash = %s AND s.expires_at > now()""",
        (hashed(token),),
    ).fetchone()


def sign_out(db: psycopg.Connection, token: str) -> None:
    db.execute("DELETE FROM session WHERE token_hash = %s", (hashed(token),))


def delete_expired_sessions(db: psycopg.Connection) -> None:
    db.execute("DELETE FROM session WHERE expires_at < now()")
    db.execute("DELETE FROM invitation WHERE expires_at < now()")


# Businesses and their people


def create_business(db: psycopg.Connection, person_id: UUID, name: str) -> UUID:
    with db.transaction():
        new = db.execute("INSERT INTO business (name) VALUES (%s) RETURNING id", (name,)).fetchone()
        db.execute("INSERT INTO member VALUES (%s, %s, 'owner')", (new["id"], person_id))
    return new["id"]


def businesses(db: psycopg.Connection, person_id: UUID) -> list[dict]:
    return db.execute(
        """SELECT b.id, b.name, m.role FROM member m JOIN business b ON b.id = m.business_id
           WHERE m.person_id = %s ORDER BY b.name""",
        (person_id,),
    ).fetchall()


def choose_business(db: psycopg.Connection, token: str, person_id: UUID, business_id: UUID) -> bool:
    return bool(
        db.execute(
            """UPDATE session SET business_id = %(business)s
               WHERE token_hash = %(token)s AND EXISTS (
                 SELECT 1 FROM member WHERE person_id = %(person)s AND business_id = %(business)s)""",
            {"business": business_id, "token": hashed(token), "person": person_id},
        ).rowcount
    )


def people(db: psycopg.Connection, business_id: UUID) -> list[dict]:
    return db.execute(
        """SELECT p.id, p.name, p.email, m.role FROM member m JOIN person p ON p.id = m.person_id
           WHERE m.business_id = %s ORDER BY m.joined_at""",
        (business_id,),
    ).fetchall()


def remove_person(db: psycopg.Connection, business_id: UUID, person_id: UUID) -> str | None:
    """Returns the reason when the person cannot be removed."""
    with db.transaction():
        # Two owners removing each other at once must not leave nobody in charge.
        db.execute("SELECT 1 FROM business WHERE id = %s FOR UPDATE", (business_id,))
        found = {p["id"]: p["role"] for p in people(db, business_id)}
        if person_id not in found:
            return "This person is not in your business."
        if found[person_id] == "owner" and list(found.values()).count("owner") == 1:
            return "A business needs at least one owner."
        db.execute(
            "DELETE FROM member WHERE business_id = %s AND person_id = %s",
            (business_id, person_id),
        )
    return None


def invite(db: psycopg.Connection, business_id: UUID, email: str, role: str) -> None:
    db.execute(
        """INSERT INTO invitation (business_id, email, role, expires_at)
           VALUES (%s, %s, %s, now() + make_interval(days => %s))
           ON CONFLICT (business_id, email) DO UPDATE
           SET role = excluded.role, expires_at = excluded.expires_at""",
        (business_id, email.lower(), role, INVITATION_DAYS),
    )


def sent_invitations(db: psycopg.Connection, business_id: UUID) -> list[dict]:
    return db.execute(
        """SELECT id, email, role, expires_at FROM invitation
           WHERE business_id = %s AND expires_at > now() ORDER BY email""",
        (business_id,),
    ).fetchall()


def cancel_invitation(db: psycopg.Connection, business_id: UUID, invitation_id: UUID) -> bool:
    return bool(
        db.execute(
            "DELETE FROM invitation WHERE business_id = %s AND id = %s",
            (business_id, invitation_id),
        ).rowcount
    )


def received_invitations(db: psycopg.Connection, person: dict) -> list[dict]:
    """Only an address the login service has verified can receive an invitation."""
    if not person["email_verified"]:
        return []
    return db.execute(
        """SELECT i.id, b.name AS business, i.role
           FROM invitation i JOIN business b ON b.id = i.business_id
           WHERE i.email = %s AND i.expires_at > now() ORDER BY b.name""",
        (person["email"],),
    ).fetchall()


def accept_invitation(db: psycopg.Connection, person: dict, invitation_id: UUID) -> UUID | None:
    if not person["email_verified"]:
        return None
    with db.transaction():
        found = db.execute(
            """DELETE FROM invitation WHERE id = %s AND email = %s AND expires_at > now()
               RETURNING business_id, role""",
            (invitation_id, person["email"]),
        ).fetchone()
        if not found:
            return None
        db.execute(
            "INSERT INTO member VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
            (found["business_id"], person["id"], found["role"]),
        )
    return found["business_id"]
