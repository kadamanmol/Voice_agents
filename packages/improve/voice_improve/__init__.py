"""Suggest changes to an agent from its scores. Suggests only what the scores show."""

import re

from voice_core import Change
from voice_measure import LONG_SENTENCE, STOCK_PHRASES, TARGETS

HEADING = "HOW TO SPEAK ON THE PHONE (follow these where they differ from the text above)"


def suggest(summary: dict, agent: dict, llm: dict | None) -> list[Change]:
    """`llm` is None when the agent's script cannot be edited through this connection."""
    changes = timing(summary, agent)
    if llm is not None:
        changes += script(summary, llm)
    return changes


def over(summary: dict, name: str) -> bool:
    return summary.get(name) is not None and summary[name] > TARGETS[name]


def timing(summary: dict, agent: dict) -> list[Change]:
    changes = []
    eager = agent.get("responsiveness")
    eager = 1 if eager is None else eager
    # Faster replies and fewer cut-offs pull this setting in opposite directions.
    # Talking over people is worse than a pause, so cut-offs win.
    # One overlap can be chance or background noise, so it takes two.
    if over(summary, "cut_off_rate") and summary["caller_cut_offs"] > 1:
        if eager > 0.5:
            why = (
                f"The agent talked over the caller {summary['caller_cut_offs']} times in "
                f"{summary['caller_turns']} turns. This makes it wait a little longer."
            )
            after = round(eager - 0.2, 2)
            changes.append(Change("wait", "agent", "responsiveness", "set", eager, after, why))
    elif over(summary, "reply_delay_median") and eager < 1:
        why = (
            f"The usual reply takes {summary['reply_delay_median']:.1f} seconds. "
            "This makes the agent answer sooner."
        )
        changes.append(Change("faster", "agent", "responsiveness", "set", eager, 1, why))

    sensitive = agent.get("interruption_sensitivity")
    sensitive = 1 if sensitive is None else sensitive
    if over(summary, "false_stop_rate") and sensitive > 0.7:
        why = (
            f"The agent stopped talking {summary['stopped_for_acknowledgement']} times when the "
            'caller only said something like "okay". This makes it keep going.'
        )
        changes.append(
            Change("keep-going", "agent", "interruption_sensitivity", "set", sensitive, 0.7, why)
        )
    return changes


def script(summary: dict, llm: dict) -> list[Change]:
    changes = []
    greeting = llm.get("begin_message") or ""
    sentences = re.split(r"(?<=[.?!।])\s+", greeting)
    kept = [s for s in sentences if not any(p in s.lower() for p in STOCK_PHRASES)]
    if kept and len(kept) < len(sentences):
        why = "The greeting uses a stock phrase. You can edit the new greeting before you use it."
        changes.append(
            Change("greeting", "llm", "begin_message", "set", greeting, " ".join(kept), why)
        )

    rules, problems = [], []
    if over(summary, "longest_sentence_words"):
        rules.append("Use one or two short sentences per turn.")
        problems.append(f"a sentence of more than {LONG_SENTENCE} words")
    if summary["stock_phrases"]:
        rules.append('Use everyday words. Skip set phrases such as "certainly".')
        problems.append("stock phrases")
    if summary["turns_with_several_questions"]:
        rules.append("Ask one question, then stop and wait.")
        problems.append("several questions at once")
    if summary["written_forms"]:
        rules.append(
            'Say dates, times and amounts as a person would, such as "ten thirty in the morning".'
        )
        problems.append("dates or amounts in written form")
    prompt = llm.get("general_prompt")
    if rules and prompt and HEADING not in prompt:
        text = "\n".join([HEADING, *(f"- {r}" for r in rules)])
        why = f"We found {', '.join(problems)}. This adds rules to the end of the script."
        changes.append(Change("speech-rules", "llm", "general_prompt", "add", None, text, why))
    return changes
