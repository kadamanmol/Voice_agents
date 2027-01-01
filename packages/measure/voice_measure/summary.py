"""Combine the scores of many calls into one view of an agent version."""

from collections.abc import Iterable
from statistics import median

COUNTS = (
    "caller_turns",
    "caller_cut_offs",
    "acknowledgements",
    "stopped_for_acknowledgement",
    "stock_phrases",
    "turns_with_several_questions",
    "written_forms",
)


def summarise(calls: Iterable[dict]) -> dict:
    """Each call needs `metrics` (None when it could not be scored) and `early_hangup`."""
    calls = list(calls)
    scored = [c["metrics"] for c in calls if c["metrics"]]

    def values(name: str) -> list[float]:
        return [m[name] for m in scored if m.get(name) is not None]

    def middle(name: str) -> float | None:
        return round(median(values(name)), 2) if values(name) else None

    totals = {name: sum(values(name)) for name in COUNTS}

    def share(part: str, whole: str) -> float | None:
        return round(totals[part] / totals[whole], 3) if totals[whole] else None

    return totals | {
        "calls": len(calls),
        "scored": len(scored),
        "reply_delay_median": middle("reply_delay_median"),
        "reply_delay_p95": middle("reply_delay_p95"),
        "cut_off_rate": share("caller_cut_offs", "caller_turns"),
        "false_stop_rate": share("stopped_for_acknowledgement", "acknowledgements"),
        "longest_sentence_words": max(values("longest_sentence_words"), default=None),
        "early_hangups": sum(bool(c["early_hangup"]) for c in calls),
    }
