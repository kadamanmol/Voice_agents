"""Create a new version, get it approved, send it a share of calls, and take it back."""

import hashlib
import json
from dataclasses import asdict
from uuid import UUID

import psycopg
from voice_connectors.retell import Retell, RetellError
from voice_core import Change
from voice_measure import summarise
from voice_store import agents as store

from voice_release.checks import blockers, clearly_worse, compare

__all__ = [
    "ReleaseError",
    "answer",
    "approve",
    "bound_numbers",
    "compare",
    "create",
    "drop",
    "free_numbers",
    "return_calls",
    "set_share",
    "situation",
    "start",
    "version_in_use",
    "watch",
]

OPEN = ("testing", "approved", "live")
SHARES = (10, 25, 50, 100)
DIRECTIONS = ("inbound_agents", "outbound_agents")
# Retell changes these by itself, so they do not count as an edit.
NOT_SETTINGS = {
    "assigned_tags",
    "is_published",
    "last_modification_timestamp",
    "user_modified_timestamp",
    "version_description",
    "version_title",
}


class ReleaseError(Exception):
    """The message is shown to the person using the app."""


def fingerprint(agent: dict, llm: dict | None) -> str:
    settings = [{k: v for k, v in (x or {}).items() if k not in NOT_SETTINGS} for x in (agent, llm)]
    return hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()


def bound_numbers(retell: Retell, agent_id: str) -> list[dict]:
    """Phone numbers that use this agent."""
    return [n for n in retell.numbers() if any(entries(n, d, agent_id) for d in DIRECTIONS)]


def entries(number: dict, direction: str, agent_id: str) -> list[dict]:
    return [e for e in number.get(direction) or [] if e["agent_id"] == agent_id]


def check_fixed(retell: Retell, agent_id: str, number: dict) -> None:
    """Refuse a number that would start using a new version by itself."""
    for direction in DIRECTIONS:
        for entry in entries(number, direction, agent_id):
            if retell.follows_newest(agent_id, reference(entry)):
                raise ReleaseError(
                    f"{number['phone_number']} always uses the newest version, so a new version "
                    "would go live without approval. In Retell, set this number to a fixed "
                    "version first."
                )


def reference(entry: dict) -> int | str:
    found = entry.get("agent_version")
    return "latest" if found is None else found


def version_in_use(retell: Retell, agent_id: str, found: list[dict]) -> int | str:
    """The one version callers reach today, or the newest when no number uses the agent."""
    used = {
        retell.read_agent(agent_id, reference(entry))[0]["version"]
        for number in found
        for direction in DIRECTIONS
        for entry in entries(number, direction, agent_id)
    }
    if len(used) > 1:
        raise ReleaseError("Your phone numbers use different versions of this agent. Pick one.")
    return used.pop() if used else "latest"


def create(
    db: psycopg.Connection,
    retell: Retell,
    business_id: UUID,
    agent_id: str,
    changes: list[Change],
    who: str,
) -> UUID:
    """Make a new version in Retell that no call uses yet."""
    if not changes:
        raise ReleaseError("Pick at least one change.")
    with store.one_at_a_time(db, agent_id):
        last = store.latest_release(db, business_id, agent_id)
        if last and last["status"] in OPEN:
            raise ReleaseError("Finish or drop the version you are testing first.")
        found = bound_numbers(retell, agent_id)
        for number in found:
            check_fixed(retell, agent_id, number)
        agent, llm = retell.read_agent(agent_id, version_in_use(retell, agent_id, found))

        edits: dict[str, dict] = {"agent": {}, "llm": {}}
        for change in changes:
            value = change.after
            if change.action == "add":
                value = f"{(llm or {}).get(change.setting) or ''}\n\n{change.after}".strip()
            edits[change.part][change.setting] = value
        new = retell.create_version(agent_id, agent["version"], edits["agent"], edits["llm"])

        new_agent, new_llm = retell.read_agent(agent_id, new)
        saved = {"agent": new_agent, "llm": new_llm or {}}
        wrong = [k for part in edits for k, v in edits[part].items() if saved[part].get(k) != v]
        if wrong:
            raise ReleaseError(f"Retell did not keep these changes: {', '.join(wrong)}.")
        release_id = store.add_release(
            db,
            business_id,
            agent_id,
            agent["version"],
            new,
            [asdict(c) for c in changes],
            fingerprint(new_agent, new_llm),
        )
        store.log(db, business_id, agent_id, who, f"Created version {new}. No calls use it yet.")
        return release_id


def start(
    db: psycopg.Connection, retell: Retell, business_id: UUID, agent_id: str, who: str
) -> UUID:
    """Ask for approval of an agent that no phone number uses yet, as it is now."""
    with store.one_at_a_time(db, agent_id):
        last = store.latest_release(db, business_id, agent_id)
        if last and last["status"] in OPEN:
            raise ReleaseError("Finish or drop the version you are testing first.")
        if bound_numbers(retell, agent_id):
            raise ReleaseError("This agent already answers a phone number.")
        agent, llm = retell.read_agent(agent_id)
        version = agent["version"]
        release_id = store.add_release(
            db, business_id, agent_id, None, version, [], fingerprint(agent, llm)
        )
        store.log(db, business_id, agent_id, who, f"Prepared version {version} to go live.")
        return release_id


def summaries(db: psycopg.Connection, release: dict, *, phone_only: bool = False):
    calls = store.agent_calls(
        db, release["business_id"], release["agent_id"], phone_only=phone_only
    )
    return tuple(
        summarise(c for c in calls if c["version"] == release[v])
        for v in ("old_version", "new_version")
    )


def situation(db: psycopg.Connection, release: dict) -> dict:
    """What the business needs to see before it decides."""
    old, new = summaries(db, release)
    return {
        "comparison": compare(old, new),
        "blockers": blockers(old, new, first=release["old_version"] is None),
    }


def load(db: psycopg.Connection, business_id: UUID, release_id: UUID) -> dict:
    release = store.get_release(db, business_id, release_id)
    if not release:
        raise ReleaseError("This version does not exist.")
    return release


def check_unchanged(retell: Retell, release: dict) -> None:
    agent, llm = retell.read_agent(release["agent_id"], release["new_version"])
    if fingerprint(agent, llm) != release["fingerprint"]:
        raise ReleaseError(
            f"Version {release['new_version']} was edited in Retell after we made it, so its "
            "test results no longer apply. Return the calls or drop it, then make a new version."
        )


def approve(
    db: psycopg.Connection,
    retell: Retell,
    business_id: UUID,
    release_id: UUID,
    name: str,
    confirmed: bool,
) -> None:
    agent_id = load(db, business_id, release_id)["agent_id"]
    with store.one_at_a_time(db, agent_id):
        release = load(db, business_id, release_id)
        if release["status"] != "testing":
            raise ReleaseError("This version is not waiting for approval.")
        if not confirmed:
            raise ReleaseError(
                "Confirm that the agent says it is automated and offers a route to a person."
            )
        if found := blockers(*summaries(db, release), first=release["old_version"] is None):
            raise ReleaseError(" ".join(found))
        check_unchanged(retell, release)
        store.approve_release(db, release_id, name)
        what = f"Approved version {release['new_version']}."
        store.log(db, business_id, agent_id, name, what)


def bindings(number: dict) -> dict:
    return {d: number.get(d) or [] for d in DIRECTIONS}


def split(original: dict, agent_id: str, version: int, percent: int) -> dict:
    """Give the new version a share, and leave the rest exactly as it was."""
    result = {}
    for direction, found in original.items():
        mine = [e for e in found if e["agent_id"] == agent_id]
        if not mine:
            continue
        if len(found) > 1:
            raise ReleaseError("This number already splits its calls in Retell. End that first.")
        new = {"agent_id": agent_id, "agent_version": version, "weight": percent / 100}
        old = mine[0] | {"weight": round(1 - percent / 100, 2)}
        result[direction] = [new] if percent == 100 else [old, new]
    return result


def set_share(
    db: psycopg.Connection,
    retell: Retell,
    business_id: UUID,
    release_id: UUID,
    phone_number: str,
    percent: int,
    who: str,
) -> None:
    """Send a share of one phone number's calls to the approved version."""
    if percent not in SHARES:
        raise ReleaseError("Pick 10, 25, 50 or 100 percent.")
    agent_id = load(db, business_id, release_id)["agent_id"]
    with store.one_at_a_time(db, agent_id):
        release = load(db, business_id, release_id)
        if release["status"] not in ("approved", "live"):
            raise ReleaseError("A named person must approve this version first.")
        check_unchanged(retell, release)
        number = retell.read_number(phone_number)
        known = release["numbers"].get(phone_number)
        now = bindings(number)
        if known and not same(now, known["current"]):
            raise ReleaseError("This number was changed in Retell. Check it there first.")
        if not known:
            check_fixed(retell, agent_id, number)
        original = known["original"] if known else now
        wanted = split(original, agent_id, release["new_version"], percent)
        if not wanted:
            raise ReleaseError("This number does not use this agent.")

        move(db, retell, release, phone_number, original, wanted, percent)
        what = f"Sent {percent}% of calls on {phone_number} to version {release['new_version']}."
        store.log(db, business_id, agent_id, who, what)


def move(
    db: psycopg.Connection,
    retell: Retell,
    release: dict,
    phone_number: str,
    original: dict,
    wanted: dict,
    percent: int,
) -> None:
    """Change one phone number in Retell. The way back is saved before anything changes."""
    known = release["numbers"].get(phone_number)
    entry = {"share": percent, "original": original, "current": original | wanted}
    numbers = release["numbers"] | {phone_number: entry}
    store.save_release(db, release["id"], "live", numbers)
    try:
        retell.update_number(phone_number, wanted)
    except RetellError:
        # The change may or may not have arrived, so record what Retell has now.
        entry["current"] = bindings(retell.read_number(phone_number))
        arrived = same(entry["current"], original | wanted)
        entry["share"] = percent if arrived else (known["share"] if known else 0)
        store.save_release(db, release["id"], "live", numbers)
        raise


def free_numbers(retell: Retell) -> list[str]:
    """Phone numbers that no agent answers."""
    return [n["phone_number"] for n in retell.numbers() if not n.get("inbound_agents")]


def answer(
    db: psycopg.Connection,
    retell: Retell,
    business_id: UUID,
    release_id: UUID,
    phone_number: str,
    who: str,
) -> None:
    """Let the approved version answer a phone number that no agent answers today."""
    agent_id = load(db, business_id, release_id)["agent_id"]
    with store.one_at_a_time(db, agent_id):
        release = load(db, business_id, release_id)
        if release["status"] not in ("approved", "live"):
            raise ReleaseError("A named person must approve this version first.")
        check_unchanged(retell, release)
        now = bindings(retell.read_number(phone_number))
        if now["inbound_agents"]:
            raise ReleaseError("An agent already answers this number.")
        new = {"agent_id": agent_id, "agent_version": release["new_version"], "weight": 1}
        move(db, retell, release, phone_number, now, {"inbound_agents": [new]}, 100)
        what = f"Version {release['new_version']} now answers {phone_number}."
        store.log(db, business_id, agent_id, who, what)


def same(one: dict, other: dict) -> bool:
    def plain(found: dict) -> dict:
        return {
            d: sorted(
                (e["agent_id"], str(e.get("agent_version")), round(e.get("weight", 1), 4))
                for e in found.get(d) or []
            )
            for d in DIRECTIONS
        }

    return plain(one) == plain(other)


def return_calls(
    db: psycopg.Connection,
    retell: Retell,
    business_id: UUID,
    release_id: UUID,
    who: str,
    reason: str = "",
) -> None:
    """Send every call back to the setup each number had before the release."""
    agent_id = load(db, business_id, release_id)["agent_id"]
    with store.one_at_a_time(db, agent_id):
        release = load(db, business_id, release_id)
        if release["status"] != "live":
            raise ReleaseError("No calls are using this version.")
        new = (agent_id, release["new_version"])
        for phone_number, entry in release["numbers"].items():
            now = bindings(retell.read_number(phone_number))
            changed = {
                d: entry["original"][d] or None
                for d in DIRECTIONS
                if any((e["agent_id"], e.get("agent_version")) == new for e in now[d])
            }
            # A number that no longer uses the new version was changed in Retell. Leave it alone.
            if changed:
                retell.update_number(phone_number, changed)
            entry |= {"share": 0, "current": now | changed}
            store.save_release(db, release_id, "live", release["numbers"])
        store.save_release(db, release_id, "returned", release["numbers"])
        if release["old_version"] is None:
            what = f"Version {release['new_version']} stopped answering calls."
        else:
            what = f"Returned all calls to version {release['old_version']}. {reason}".strip()
        store.log(db, business_id, agent_id, who, what)


def remove_version(retell: Retell, release: dict) -> str:
    """Delete our unused copy, so nothing that follows the newest version picks it up."""
    agent_id, version = release["agent_id"], release["new_version"]
    in_use = any(
        reference(e) == version
        for n in bound_numbers(retell, agent_id)
        for d in DIRECTIONS
        for e in entries(n, d, agent_id)
    )
    if in_use:
        raise ReleaseError("A phone number uses this version in Retell. Change that first.")
    agent, llm = retell.read_agent(agent_id, version)
    if fingerprint(agent, llm) != release["fingerprint"]:
        return f"Dropped version {version}. It was edited in Retell, so we left it there."
    retell.delete_version(agent_id, version)
    return f"Dropped version {version} and deleted it from Retell."


def drop(
    db: psycopg.Connection, retell: Retell, business_id: UUID, release_id: UUID, who: str
) -> None:
    """Stop testing a version, or close a release once every call uses it."""
    agent_id = load(db, business_id, release_id)["agent_id"]
    with store.one_at_a_time(db, agent_id):
        release = load(db, business_id, release_id)
        version = release["new_version"]
        if release["old_version"] is None and release["status"] in ("testing", "approved"):
            # This is the business's own agent, not a copy we made, so it stays.
            status, what = "dropped", f"Version {version} will not go live for now."
        elif release["status"] in ("testing", "approved"):
            status, what = "dropped", remove_version(retell, release)
        elif release["status"] == "live" and all(
            n["share"] == 100 for n in release["numbers"].values()
        ):
            status, what = "finished", f"Finished. Version {version} is now the normal version."
        else:
            raise ReleaseError("Some calls still use the old version. Move them all first.")
        store.save_release(db, release_id, status, release["numbers"])
        store.log(db, business_id, agent_id, who, what)


def watch(db: psycopg.Connection, retell: Retell, release: dict) -> bool:
    """Import an agent's new calls, and take a live version back if it is clearly worse."""
    store.add_platform_calls(db, release["business_id"], retell.recent_calls(release["agent_id"]))
    if release["status"] != "live":
        return False
    reason = clearly_worse(*summaries(db, release, phone_only=True))
    if reason:
        return_calls(db, retell, release["business_id"], release["id"], "Automatic check", reason)
    return bool(reason)
