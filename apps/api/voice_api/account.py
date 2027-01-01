"""The signed-in person, their businesses, the people in them and the Retell key."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, StringConstraints
from voice_connectors.retell import Retell
from voice_store import accounts, agents

from voice_api.access import AnyMember, Db, Owner, Person, cookie_name

router = APIRouter(prefix="/api")
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
]
Key = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=200, pattern=r"^[\x21-\x7e]+$")
]


def signed_in_only(person: dict) -> None:
    if accounts.local_mode():
        raise HTTPException(409, "This is not available on your own computer without a login.")


@router.get("/me")
def me(db: Db, person: Person) -> dict:
    local = accounts.local_mode()
    found = [] if local else accounts.businesses(db, person["id"])
    business = person["business_id"]
    return {
        "name": person["name"],
        "email": person["email"],
        "local": local,
        "business": business,
        "owner": person["role"] == "owner",
        "businesses": found,
        "invitations": [] if local else accounts.received_invitations(db, person),
        "connected": bool(business) and accounts.has_key(db, business),
    }


class NewBusiness(BaseModel):
    name: Name


@router.post("/businesses", status_code=204)
def create_business(request: Request, db: Db, person: Person, body: NewBusiness) -> None:
    signed_in_only(person)
    new = accounts.create_business(db, person["id"], body.name)
    accounts.choose_business(db, request.cookies[cookie_name()], person["id"], new)


@router.post("/businesses/{business_id}/open", status_code=204)
def open_business(request: Request, db: Db, person: Person, business_id: UUID) -> None:
    signed_in_only(person)
    token = request.cookies[cookie_name()]
    if not accounts.choose_business(db, token, person["id"], business_id):
        raise HTTPException(404, "This business does not exist.")


@router.post("/invitations/{invitation_id}/accept", status_code=204)
def accept(request: Request, db: Db, person: Person, invitation_id: UUID) -> None:
    signed_in_only(person)
    business = accounts.accept_invitation(db, person, invitation_id)
    if not business:
        raise HTTPException(404, "This invitation does not exist or has ended.")
    who = f"{person['name']} ({person['email']})"
    agents.log(db, business, None, who, "Joined the business.")
    accounts.choose_business(db, request.cookies[cookie_name()], person["id"], business)


@router.get("/account")
def account(db: Db, member: AnyMember) -> dict:
    return {
        "people": accounts.people(db, member.business),
        "invitations": accounts.sent_invitations(db, member.business),
        "actions": agents.account_actions(db, member.business) if member.owner else [],
    }


class Invitation(BaseModel):
    email: Email
    role: Literal["owner", "member"]


@router.post("/account/invitations", status_code=204)
def invite(db: Db, owner: Owner, person: Person, body: Invitation) -> None:
    signed_in_only(person)
    if body.email.lower() in [p["email"] for p in accounts.people(db, owner.business)]:
        raise HTTPException(409, "This person is already in your business.")
    accounts.invite(db, owner.business, body.email, body.role)
    agents.log(db, owner.business, None, owner.who, f"Invited {body.email} as {body.role}.")


@router.delete("/account/invitations/{invitation_id}", status_code=204)
def cancel(db: Db, owner: Owner, invitation_id: UUID) -> None:
    if not accounts.cancel_invitation(db, owner.business, invitation_id):
        raise HTTPException(404, "This invitation does not exist.")
    agents.log(db, owner.business, None, owner.who, "Cancelled an invitation.")


@router.delete("/account/people/{person_id}", status_code=204)
def remove(db: Db, owner: Owner, person_id: UUID) -> None:
    removed = next((p for p in accounts.people(db, owner.business) if p["id"] == person_id), None)
    if reason := accounts.remove_person(db, owner.business, person_id):
        raise HTTPException(409, reason)
    agents.log(db, owner.business, None, owner.who, f"Removed {removed['email']}.")


class Connection(BaseModel):
    key: Key


@router.put("/account/retell", status_code=204)
def connect(db: Db, owner: Owner, person: Person, body: Connection) -> None:
    signed_in_only(person)
    account = Retell(body.key)
    account.list_agents()  # fails if Retell does not accept the key
    for release in agents.live_releases(db):
        if release["business_id"] == owner.business:
            # A key for another Retell account would leave these calls with no way back.
            account.read_agent(release["agent_id"], release["new_version"])
    accounts.save_key(db, owner.business, body.key)
    agents.log(db, owner.business, None, owner.who, "Connected Retell.")


@router.delete("/account/retell", status_code=204)
def disconnect(db: Db, owner: Owner, person: Person) -> None:
    signed_in_only(person)
    if any(r["business_id"] == owner.business for r in agents.live_releases(db)):
        raise HTTPException(409, "A new version is taking calls. Return or finish it first.")
    accounts.save_key(db, owner.business, None)
    agents.log(db, owner.business, None, owner.who, "Disconnected Retell.")
