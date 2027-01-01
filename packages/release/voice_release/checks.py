"""Decide whether a new version may go live, and whether a live one must be taken back."""

from math import sqrt

from voice_measure import TARGETS

TEST_CALLS = 5  # scored calls each version needs before approval
LIVE_CALLS = 20  # live calls the new version needs before we judge it

COUNTED = {
    "cut_off_rate": "caller_cut_offs",
    "false_stop_rate": "stopped_for_acknowledgement",
}
LABELS = {
    "reply_delay_median": "Usual reply",
    "reply_delay_p95": "Slowest replies",
    "cut_off_rate": "Talked over the caller",
    "false_stop_rate": 'Stopped for "okay"',
    "longest_sentence_words": "Longest sentence",
}


def compare(old: dict, new: dict) -> list[dict]:
    """A measure passes when the new version meets the target or is no worse than the old one."""
    rows = []
    for name, label in LABELS.items():
        before, after = old[name], new[name]
        if after is None:
            # Callers may simply never say "okay". Every other measure must have a value.
            ok = name == "false_stop_rate"
        else:
            ok = after <= TARGETS[name] or (before is not None and after <= before)
            # One overlap in a few test calls can be chance or background noise.
            ok = ok or (name in COUNTED and new[COUNTED[name]] <= 1)
        rows.append(
            {
                "measure": name,
                "label": label,
                "old": before,
                "new": after,
                "target": TARGETS[name],
                "ok": ok,
            }
        )
    return rows


def blockers(old: dict, new: dict, *, first: bool = False) -> list[str]:
    """Plain reasons why the new version cannot be approved yet.

    The `first` version of a new agent has nothing to beat, so it must meet every goal.
    """
    found = []
    for name, summary in (("current", old), ("new", new)):
        if first and name == "current":
            continue
        if summary["scored"] < TEST_CALLS:
            found.append(
                f"{'This agent' if first else f'The {name} version'} needs {TEST_CALLS} scored calls. It has {summary['scored']}."
            )
    if not found:
        found = [
            f"{r['label']} {'misses the goal' if first else 'got worse'}."
            for r in compare(old, new)
            if not r["ok"]
        ]
    return found


def clearly_worse(old: dict, new: dict) -> str | None:
    """Judge live calls. Returns the reason, or None when there is no clear problem."""
    if new["calls"] < LIVE_CALLS or old["calls"] < LIVE_CALLS:
        return None
    before, after = old["early_hangups"] / old["calls"], new["early_hangups"] / new["calls"]
    pooled = (old["early_hangups"] + new["early_hangups"]) / (old["calls"] + new["calls"])
    error = sqrt(pooled * (1 - pooled) * (1 / old["calls"] + 1 / new["calls"]))
    if error and (after - before) / error > 1.96:
        return f"Early hang-ups rose from {before:.0%} to {after:.0%}."
    for name, margin in (("reply_delay_median", 0.5), ("cut_off_rate", 0.05)):
        if new["scored"] < LIVE_CALLS or old["scored"] < LIVE_CALLS:
            continue
        if old[name] is None or new[name] is None or new[name] <= TARGETS[name]:
            continue
        if new[name] > old[name] + margin:
            return f"{LABELS[name]} got worse."
    return None
