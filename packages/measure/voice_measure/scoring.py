"""Turn a call into scores and marked moments."""

import re
from statistics import median
from typing import Literal

from voice_core import Call, Finding, Report

SLOW_REPLY = 1.2  # seconds
ACKNOWLEDGEMENTS = {
    "ok", "okay", "yes", "yeah", "right", "sure", "uh-huh", "mm-hmm", "haan", "haan ji",
    "ji", "achha", "theek hai", "हाँ", "हां", "जी", "हाँ जी", "ओके", "अच्छा", "ठीक है",
}  # fmt: skip
STOCK_PHRASES = (
    "great question", "certainly", "i understand your concern", "thank you for providing",
    "is there anything else i can assist", "your call is important", "kripya", "dhanyavaad",
    "कृपया", "धन्यवाद",
)  # fmt: skip
WRITTEN_FORM = re.compile(r"\d|[₹$%/&]")
LONG_SENTENCE = 20  # words
TARGETS = {
    "reply_delay_median": SLOW_REPLY,
    "reply_delay_p95": 2.5,
    "cut_off_rate": 0.02,  # 1 caller turn in 50
    "false_stop_rate": 0.05,  # 1 acknowledgement in 20
    "longest_sentence_words": LONG_SENTENCE,
}


def is_acknowledgement(text: str) -> bool:
    return text.strip(" \t\n.,!?।-").lower() in ACKNOWLEDGEMENTS


def percentile_95(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]


def timing(call: Call) -> tuple[dict, list[Finding]]:
    agent, caller = call.by("agent"), call.by("caller")
    delays, findings = [], []
    cut_offs = false_stops = acknowledgements = 0

    for turn in caller:
        speaking = next((a for a in agent if a.start < turn.start < a.end), None)
        if speaking and is_acknowledgement(turn.text):
            acknowledgements += 1
            unfinished = not speaking.text.rstrip().endswith((".", "?", "!", "।"))
            if unfinished and speaking.end - turn.start < 0.8:
                false_stops += 1
                findings.append(
                    Finding("stopped_for_acknowledgement", turn.start, speaking.end, turn.text)
                )
            continue

        interrupting = next((a for a in agent if turn.start < a.start < turn.end - 0.2), None)
        if interrupting:
            if not is_acknowledgement(interrupting.text):
                cut_offs += 1
                findings.append(
                    Finding("caller_cut_off", interrupting.start, turn.end, interrupting.text)
                )
            continue

        reply = next((a for a in agent if a.start >= turn.end - 0.2), None)
        following = next((c for c in caller if c.start > turn.start), None)
        if reply and (following is None or reply.start < following.start):
            delay = max(0.0, reply.start - turn.end)
            delays.append(delay)
            if delay > SLOW_REPLY:
                findings.append(
                    Finding("slow_reply", turn.end, reply.start, f"{delay:.1f} seconds of silence")
                )

    return {
        "reply_delay_median": round(median(delays), 2) if delays else None,
        "reply_delay_p95": round(percentile_95(delays), 2) if delays else None,
        "caller_turns": len(caller),
        "caller_cut_offs": cut_offs,
        "acknowledgements": acknowledgements,
        "stopped_for_acknowledgement": false_stops,
    }, findings


def wording(call: Call, heard: bool) -> tuple[dict, list[Finding]]:
    findings = []
    longest = stock = written = multi_question = 0
    for turn in call.by("agent"):
        text = turn.text
        for sentence in re.split(r"(?<=[.?!।])\s+", text):
            words = len(sentence.split())
            longest = max(longest, words)
            if words > LONG_SENTENCE:
                findings.append(Finding("long_sentence", turn.start, turn.end, sentence))
        for phrase in STOCK_PHRASES:
            if phrase in text.lower():
                stock += 1
                findings.append(Finding("stock_phrase", turn.start, turn.end, phrase))
        if not heard and WRITTEN_FORM.search(text):
            written += 1
            findings.append(Finding("written_form", turn.start, turn.end, text))
        if text.count("?") > 1:
            multi_question += 1
            findings.append(Finding("several_questions", turn.start, turn.end, text))
    return {
        "longest_sentence_words": longest,
        "stock_phrases": stock,
        "written_forms": None if heard else written,
        "turns_with_several_questions": multi_question,
    }, findings


def score(call: Call, *, words: Literal["exact", "heard", "unclear"] = "exact") -> Report:
    """Score a call. `words` says how far the text can be trusted.

    exact: the agent platform gave us the text.
    heard: speech recognition wrote it. "Ten thirty" becomes "10:30", so digits prove nothing.
    unclear: speech recognition is too weak in this language, so only timing is scored.
    """
    metrics, findings = timing(call)
    wording_metrics, wording_findings = wording(call, heard=words != "exact")
    if words == "unclear":
        wording_metrics, wording_findings = dict.fromkeys(wording_metrics), []
    ordered = sorted(findings + wording_findings, key=lambda f: f.start)
    return Report(call.id, call.version, metrics | wording_metrics, ordered)
