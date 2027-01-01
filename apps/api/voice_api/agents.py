"""Agents on a voice platform: their scores, suggested changes and releases."""

from dataclasses import replace
from typing import Annotated
from uuid import UUID

import voice_release as release
from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, Field
from voice_connectors.retell import Retell
from voice_core import Change
from voice_improve import suggest
from voice_measure import summarise
from voice_store import agents as store

from voice_api.access import AnyMember, Business, Db, Owner, Platform

router = APIRouter(prefix="/api")
AgentId = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{1,100}$")]


@router.get("/agents")
def list_agents(retell: Platform) -> list[dict]:
    return sorted(retell.list_agents(), key=lambda a: a["name"].lower())


def by_version(calls: list[dict]) -> dict[int, dict]:
    versions = sorted({c["version"] for c in calls}, reverse=True)
    return {v: summarise(c for c in calls if c["version"] == v) for v in versions}


def suggestions(
    db: Db, retell: Retell, business: UUID, agent_id: str
) -> tuple[int | None, list[Change]]:
    """Changes for the version callers reach today, from that version's own scores."""
    in_use = release.version_in_use(retell, agent_id, release.bound_numbers(retell, agent_id))
    agent, llm = retell.read_agent(agent_id, in_use)
    calls = store.agent_calls(db, business, agent_id)
    summary = by_version(calls).get(agent["version"])
    if not summary or not summary["scored"]:
        return agent["version"], []
    return agent["version"], suggest(summary, agent, llm)


@router.get("/agents/{agent_id}")
def read_agent(db: Db, retell: Platform, business: Business, agent_id: AgentId) -> dict:
    agent, llm = retell.read_agent(agent_id)
    numbers = release.bound_numbers(retell, agent_id)
    calls = store.agent_calls(db, business, agent_id)
    problem = None
    version, changes = None, []
    try:
        version, changes = suggestions(db, retell, business, agent_id)
    except release.ReleaseError as error:
        problem = str(error)
    current = store.latest_release(db, business, agent_id)
    if current:
        current = {k: v for k, v in current.items() if k not in ("business_id", "fingerprint")}
        current |= release.situation(db, current | {"business_id": business})
    waiting_for_number = current and current["status"] in ("approved", "live")
    return {
        "id": agent_id,
        "name": agent.get("agent_name") or "Unnamed agent",
        "version": version,
        "script_editable": llm is not None,
        "numbers": [n["phone_number"] for n in numbers],
        "free_numbers": release.free_numbers(retell) if waiting_for_number else [],
        "waiting": sum(c["status"] in ("waiting", "working") for c in calls),
        "versions": [{"version": v} | s for v, s in by_version(calls).items()],
        "calls": [{k: v for k, v in c.items() if k != "metrics"} for c in calls[:50]],
        "suggestions": changes,
        "problem": problem,
        "release": current,
        "actions": store.actions(db, business, agent_id),
    }


@router.post("/agents/{agent_id}/calls")
def import_calls(db: Db, retell: Platform, business: Business, agent_id: AgentId) -> dict:
    return {"added": store.add_platform_calls(db, business, retell.recent_calls(agent_id))}


class Pick(BaseModel):
    id: str
    text: Annotated[str, Field(min_length=1, max_length=5000)] | None = None


class NewVersion(BaseModel):
    changes: list[Pick]


@router.post("/agents/{agent_id}/versions", status_code=201)
def create_version(
    db: Db, retell: Platform, member: AnyMember, agent_id: AgentId, body: NewVersion
) -> dict:
    offered = {c.id: c for c in suggestions(db, retell, member.business, agent_id)[1]}
    picked = []
    for pick in body.changes:
        change = offered.get(pick.id)
        if not change:
            raise HTTPException(409, "The suggestions have changed. Reload the page.")
        if pick.text and isinstance(change.after, str):
            change = replace(change, after=pick.text.strip())
        picked.append(change)
    return {"id": release.create(db, retell, member.business, agent_id, picked, member.who)}


@router.post("/agents/{agent_id}/go-live", status_code=201)
def go_live(db: Db, retell: Platform, member: AnyMember, agent_id: AgentId) -> dict:
    """Start the approval of a new agent. It answers no calls until an owner says so."""
    return {"id": release.start(db, retell, member.business, agent_id, member.who)}


class Approval(BaseModel):
    confirmed: bool


@router.post("/releases/{release_id}/approve", status_code=204)
def approve(db: Db, retell: Platform, owner: Owner, release_id: UUID, body: Approval) -> None:
    release.approve(db, retell, owner.business, release_id, owner.who, body.confirmed)


class Share(BaseModel):
    number: str
    percent: int


@router.post("/releases/{release_id}/share", status_code=204)
def set_share(db: Db, retell: Platform, owner: Owner, release_id: UUID, body: Share) -> None:
    release.set_share(db, retell, owner.business, release_id, body.number, body.percent, owner.who)


class Answer(BaseModel):
    number: str


@router.post("/releases/{release_id}/answer", status_code=204)
def answer(db: Db, retell: Platform, owner: Owner, release_id: UUID, body: Answer) -> None:
    release.answer(db, retell, owner.business, release_id, body.number, owner.who)


@router.post("/releases/{release_id}/return", status_code=204)
def return_calls(db: Db, retell: Platform, member: AnyMember, release_id: UUID) -> None:
    """Going back is always safe, so every member can do it."""
    release.return_calls(db, retell, member.business, release_id, member.who)


@router.post("/releases/{release_id}/close", status_code=204)
def close(db: Db, retell: Platform, member: AnyMember, release_id: UUID) -> None:
    release.drop(db, retell, member.business, release_id, member.who)


@router.get("/requests")
def list_requests(db: Db, business: Business) -> list[dict]:
    return store.requests(db, business)


class Handled(BaseModel):
    done: bool


@router.put("/requests/{call_id}", status_code=204)
def handle_request(db: Db, member: AnyMember, call_id: UUID, body: Handled) -> None:
    who = member.who if body.done else None
    if not store.handle_request(db, member.business, call_id, who):
        raise HTTPException(404, "This request does not exist.")
