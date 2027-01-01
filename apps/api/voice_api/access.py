"""Who is asking, and for which business. Every endpoint gets its business from here."""

import os
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

import psycopg
import voice_store as store
from fastapi import Depends, HTTPException, Request
from voice_connectors.retell import Retell
from voice_store import accounts


def public_url() -> str:
    return os.environ.get("PUBLIC_URL", "http://127.0.0.1:3000").rstrip("/")


def secure() -> bool:
    return public_url().startswith("https://")


def cookie_name() -> str:
    # Browsers accept a __Host- cookie only over HTTPS and only from this exact site.
    return "__Host-session" if secure() else "session"


def database() -> Iterator[psycopg.Connection]:
    with store.connect() as db:
        yield db


Db = Annotated[psycopg.Connection, Depends(database)]


def signed_in(request: Request, db: Db) -> dict:
    """The person, and the business they are working in, if any."""
    if accounts.local_mode():
        return {
            "id": None,
            "name": "Local user",
            "email": "",
            "email_verified": False,
            "business_id": accounts.LOCAL_BUSINESS,
            "role": "owner",
        }
    token = request.cookies.get(cookie_name())
    person = accounts.read_session(db, token) if token else None
    if not person:
        raise HTTPException(401, "Please sign in.")
    return person


Person = Annotated[dict, Depends(signed_in)]


@dataclass(frozen=True)
class Member:
    business: UUID
    who: str  # for the record of actions
    owner: bool


def current_member(person: Person) -> Member:
    if not person["business_id"]:
        raise HTTPException(403, "Create or choose a business first.")
    who = f"{person['name']} ({person['email']})" if person["email"] else person["name"]
    return Member(person["business_id"], who, person["role"] == "owner")


AnyMember = Annotated[Member, Depends(current_member)]


def current_owner(member: AnyMember) -> Member:
    if not member.owner:
        raise HTTPException(403, "Only an owner of this business can do this.")
    return member


Owner = Annotated[Member, Depends(current_owner)]


def current_business(member: AnyMember) -> UUID:
    return member.business


Business = Annotated[UUID, Depends(current_business)]


def platform(db: Db, business: Business) -> Retell:
    return accounts.connection(db, business)


Platform = Annotated[Retell, Depends(platform)]
