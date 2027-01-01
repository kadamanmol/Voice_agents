"""Scores calls one at a time, and watches versions that are live."""

import json
import logging
import tempfile
import time
from dataclasses import asdict
from functools import cache
from pathlib import Path

import voice_release
import voice_store as store
from voice_connectors import retell
from voice_measure import score
from voice_store import accounts, agents

from voice_worker.audio import Unusable, convert
from voice_worker.listen import UNCLEAR, Listener, LocalListener, to_call

log = logging.getLogger("worker")
load = cache(LocalListener)
# Our test calls showed that the speech model mishears too many Hindi words to judge them.
CLEAR_WORDS = {"en"}


WATCH_EVERY = 300  # seconds


def analyse_platform_call(job: dict, account: retell.Retell) -> dict:
    """Score a Retell call from its own word timings, which needs no speech models."""
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        account.download(job["platform_id"], folder)
        recording = folder / f"{job['platform_id']}.wav"
        if not recording.exists():
            raise Unusable("Retell has no recording of this call with separate channels.")
        details = json.loads((folder / f"{job['platform_id']}.json").read_text())
        call = retell.to_call(details, recording)
        if not call.by("agent"):
            raise Unusable("The agent did not speak in this call.")
        store.wav_path(job["id"]).write_bytes(recording.read_bytes())
    report = asdict(score(call)) | {"turns": [asdict(t) for t in call.turns]}
    return report | {"answers": retell.answers(details)}


def watch_releases(db) -> None:
    for release in agents.live_releases(db):
        try:
            voice_release.watch(db, accounts.connection(db, release["business_id"]), release)
        except (retell.RetellError, voice_release.ReleaseError) as reason:
            log.warning("Release %s could not be checked: %s", release["id"], reason)


def analyse(db, job: dict, listener: Listener | None = None) -> dict:
    if job["platform_id"]:
        return analyse_platform_call(job, accounts.connection(db, job["business_id"]))
    wav = store.wav_path(job["id"])
    convert(store.upload_path(job["id"]), wav)
    listener = listener or load(job["language"])
    call = to_call(str(job["id"]), job["name"], wav, job["agent_channel"], listener)
    if {t.speaker for t in call.turns if t.text != UNCLEAR} != {"agent", "caller"}:
        raise Unusable("We could not hear speech from both people.")
    words = "heard" if job["language"] in CLEAR_WORDS else "unclear"
    report = asdict(score(call, words=words))
    return report | {"turns": [asdict(t) for t in call.turns]}


def run_once(db, listener: Listener | None = None) -> bool:
    """Handle one call. Returns False when there is nothing to do."""
    job = store.take_job(db)
    if not job:
        return False
    try:
        store.finish(db, job["id"], analyse(db, job, listener))
        store.upload_path(job["id"]).unlink(missing_ok=True)
    except (Unusable, retell.RetellError) as reason:
        store.fail(db, job["id"], str(reason))
        store.delete_files(job["id"])
    except Exception:
        log.exception("Call %s failed", job["id"])
        store.fail(db, job["id"], "Something went wrong on our side. Please try this call again.")
        store.delete_files(job["id"])
    return True


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    with store.connect() as db:
        store.prepare(db)
        watched = 0.0
        while True:
            if time.monotonic() - watched > WATCH_EVERY or not watched:
                watch_releases(db)
                watched = time.monotonic()
            store.delete_expired(db)
            accounts.delete_expired_sessions(db)
            if not run_once(db):
                time.sleep(2)


if __name__ == "__main__":
    main()
