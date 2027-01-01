"""Set up an agent for a business that has none."""

from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StringConstraints, model_validator
from voice_setup import LANGUAGES, Brief, build, greeting, options, packs, script
from voice_store import agents as store

from voice_api.access import AnyMember, Db, Platform

router = APIRouter(prefix="/api")


def line(longest: int):
    """Text on one line, so it cannot add sections of its own to the script."""
    return StringConstraints(
        strip_whitespace=True, min_length=1, max_length=longest, pattern=r"^[^\r\n]*$"
    )


class Form(BaseModel):
    business: Annotated[str, line(80)]
    agent: Annotated[str, line(30)]
    pack: str
    language: str
    voice: str
    ask: Annotated[list[Annotated[str, line(100)]], Field(min_length=1, max_length=8)]
    facts: Annotated[str, Field(max_length=5000)] = ""
    notice: Annotated[str, Field(max_length=300)] = ""
    person: Annotated[str, StringConstraints(pattern=r"^\+[1-9]\d{6,14}$")] | None = None

    @model_validator(mode="after")
    def known(self):
        if self.pack not in packs():
            raise ValueError("Unknown industry.")
        if self.language not in LANGUAGES or self.voice not in LANGUAGES[self.language].voices:
            raise ValueError("This voice does not speak this language.")
        if len({a.lower() for a in self.ask}) < len(self.ask):
            raise ValueError("The same detail is listed twice.")
        return self

    def brief(self) -> Brief:
        return Brief(**self.model_dump(exclude={"greeting"}) | {"ask": tuple(self.ask)})


class NewAgent(Form):
    greeting: Annotated[str, line(500)]


@router.get("/setup")
def read_options(_: AnyMember) -> dict:
    return options()


@router.post("/setup/preview")
def preview(_: AnyMember, form: Form) -> dict:
    return {"greeting": greeting(form.brief()), "script": script(form.brief())}


@router.post("/agents", status_code=201)
def create_agent(db: Db, retell: Platform, member: AnyMember, form: NewAgent) -> dict:
    """Make the agent in Retell. It has no phone number, so nobody can call it yet."""
    if "automat" not in form.greeting.lower():
        raise HTTPException(409, "The greeting must say that the assistant is automated.")
    agent, llm = build(form.brief(), form.greeting)
    agent_id = retell.create_agent(agent, llm)
    store.log(db, member.business, agent_id, member.who, "Created this agent. It has no number.")
    return {"id": agent_id}
