"""Scores uploaded calls one at a time."""

import logging
import time
from dataclasses import asdict
from functools import cache

import voice_store as store
from voice_measure import score

from voice_worker.audio import Unusable, convert
from voice_worker.listen import UNCLEAR, Listener, LocalListener, to_call

log = logging.getLogger("worker")
load = cache(LocalListener)
# Our test calls showed that the speech model mishears too many Hindi words to judge them.
CLEAR_WORDS = {"en"}


def analyse(job: dict, listener: Listener | None = None) -> dict:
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
        store.finish(db, job["id"], analyse(job, listener))
        store.upload_path(job["id"]).unlink(missing_ok=True)
    except Unusable as reason:
        store.fail(db, job["id"], str(reason))
        store.delete_files(job["id"])
    except Exception:
        log.exception("Call %s failed", job["id"])
        store.fail(db, job["id"], "Something went wrong on our side. Please upload it again.")
        store.delete_files(job["id"])
    return True


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    with store.connect() as db:
        store.prepare(db)
        while True:
            store.delete_expired(db)
            if not run_once(db):
                time.sleep(2)


if __name__ == "__main__":
    main()
