"""Agents on a voice platform: their scores, suggested changes and releases."""

from dataclasses import replace
from typing import Annotated
from uuid import UUID

import voice_release as release
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from voice_connectors import retell
from voice_core import Change
from voice_improve import suggest
from voice_measure import summarise
from voice_store import agents as store

from voice_api.access import USER, Business, Db

router = APIRouter(prefix="/api")


@router.get("/agents")
def list_agents() -> list[dict]:
    return sorted(retell.list_agents(), key=lambda a: a["name"].lower())


def by_version(calls: list[dict]) -> dict[int, dict]:
    versions = sorted({c["version"] for c in calls}, reverse=True)
    return {v: summarise(c for c in calls if c["version"] == v) for v in versions}


def suggestions(db: Db, business: Business, agent_id: str) -> tuple[int | None, list[Change]]:
    """Changes for the version callers reach today, from that version's own scores."""
    in_use = release.version_in_use(agent_id, release.bound_numbers(agent_id))
    agent, llm = retell.read_agent(agent_id, in_use)
    calls = store.agent_calls(db, business, agent_id)
    summary = by_version(calls).get(agent["version"])
    if not summary or not summary["scored"]:
        return agent["version"], []
    return agent["version"], suggest(summary, agent, llm)


@router.get("/agents/{agent_id}")
def read_agent(db: Db, business: Business, agent_id: str) -> dict:
    agent, llm = retell.read_agent(agent_id)
    numbers = release.bound_numbers(agent_id)
    calls = store.agent_calls(db, business, agent_id)
    problem = None
    version, changes = None, []
    try:
        version, changes = suggestions(db, business, agent_id)
    except release.ReleaseError as error:
        problem = str(error)
    current = store.latest_release(db, business, agent_id)
    if current:
        current = {k: v for k, v in current.items() if k not in ("business_id", "fingerprint")}
        current |= release.situation(db, current | {"business_id": business})
    return {
        "id": agent_id,
        "name": agent.get("agent_name") or "Unnamed agent",
        "version": version,
        "script_editable": llm is not None,
        "numbers": [n["phone_number"] for n in numbers],
        "waiting": sum(c["status"] in ("waiting", "working") for c in calls),
        "versions": [{"version": v} | s for v, s in by_version(calls).items()],
        "calls": [{k: v for k, v in c.items() if k != "metrics"} for c in calls[:50]],
        "suggestions": changes,
        "problem": problem,
        "release": current,
        "actions": store.actions(db, business, agent_id),
    }


@router.post("/agents/{agent_id}/calls")
def import_calls(db: Db, business: Business, agent_id: str) -> dict:
    return {"added": store.add_platform_calls(db, business, retell.recent_calls(agent_id))}


class Pick(BaseModel):
    id: str
    text: Annotated[str, Field(min_length=1, max_length=5000)] | None = None


class NewVersion(BaseModel):
    changes: list[Pick]


@router.post("/agents/{agent_id}/versions", status_code=201)
def create_version(db: Db, business: Business, agent_id: str, body: NewVersion) -> dict:
    offered = {c.id: c for c in suggestions(db, business, agent_id)[1]}
    picked = []
    for pick in body.changes:
        change = offered.get(pick.id)
        if not change:
            raise HTTPException(409, "The suggestions have changed. Reload the page.")
        if pick.text and isinstance(change.after, str):
            change = replace(change, after=pick.text.strip())
        picked.append(change)
    return {"id": release.create(db, business, agent_id, picked, USER)}


class Approval(BaseModel):
    name: Annotated[str, Field(max_length=100)]
    confirmed: bool


@router.post("/releases/{release_id}/approve", status_code=204)
def approve(db: Db, business: Business, release_id: UUID, body: Approval) -> None:
    release.approve(db, business, release_id, body.name, body.confirmed)


class Share(BaseModel):
    number: str
    percent: int


@router.post("/releases/{release_id}/share", status_code=204)
def set_share(db: Db, business: Business, release_id: UUID, body: Share) -> None:
    release.set_share(db, business, release_id, body.number, body.percent, USER)


@router.post("/releases/{release_id}/return", status_code=204)
def return_calls(db: Db, business: Business, release_id: UUID) -> None:
    release.return_calls(db, business, release_id, USER)


@router.post("/releases/{release_id}/close", status_code=204)
def close(db: Db, business: Business, release_id: UUID) -> None:
    release.drop(db, business, release_id, USER)
