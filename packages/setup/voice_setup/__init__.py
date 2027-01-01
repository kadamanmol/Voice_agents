"""Write a new agent from a short form. It does one job: take a request for the team."""

import json
import re
from dataclasses import dataclass
from functools import cache
from importlib.resources import files

MODEL = "claude-5.5-haiku"


@dataclass(frozen=True)
class Language:
    name: str
    codes: tuple[str, ...]
    voices: dict[str, str]  # Retell voice ID to the name shown
    greeting: str
    manner: tuple[str, ...]
    time: str


ENGLISH = "Hi, this is {agent}, the automated assistant at {business}. {notice} How can I help?"
LANGUAGES = {
    "en-US": Language(
        "English (US)",
        ("en-US",),
        {"retell-Cimo": "Cimo, woman", "retell-Nico": "Nico, man"},
        ENGLISH,
        ("Plain American English, with contractions.",),
        "Thursday at a quarter past two",
    ),
    "en-GB": Language(
        "English (UK)",
        ("en-GB",),
        {"retell-Willa": "Willa, woman", "retell-Maren": "Maren, young woman"},
        ENGLISH,
        ("Plain British English, with contractions.",),
        "Thursday at quarter past two",
    ),
    "hinglish": Language(
        "Hinglish (India)",
        ("hi-IN", "en-IN"),
        {"inworld-Saanvi": "Saanvi, woman"},
        "Hi, main {agent} bol rahi hoon, {business} ki automated assistant. {notice} Bataiye, kya help chahiye?",
        (
            'Mix Hindi and English the way the caller does. Keep words like "appointment" in English.',
            'Use "aap", and feminine verb endings such as "bol rahi hoon".',
        ),
        "Thursday, shaam saade paanch baje",
    ),
}


@dataclass(frozen=True)
class Brief:
    business: str
    agent: str
    pack: str
    language: str
    voice: str
    ask: tuple[str, ...]
    facts: str = ""
    notice: str = ""
    person: str | None = None  # phone number for callers who want a person


@cache
def packs() -> dict[str, dict]:
    found = {
        f.name.removesuffix(".json"): json.loads(f.read_text(encoding="utf-8"))
        for f in files("voice_packs").iterdir()
        if f.name.endswith(".json")
    }
    return dict(sorted(found.items(), key=lambda p: (p[0] != "general", p[1]["name"])))


def options() -> dict:
    """What the form offers."""
    return {
        "packs": [{"id": k} | p for k, p in packs().items()],
        "languages": [
            {"id": k, "name": v.name, "voices": [{"id": i, "name": n} for i, n in v.voices.items()]}
            for k, v in LANGUAGES.items()
        ],
    }


def greeting(brief: Brief) -> str:
    text = LANGUAGES[brief.language].greeting.format(
        agent=brief.agent, business=brief.business, notice=brief.notice
    )
    return " ".join(text.split())


def section(title: str, lines: list[str]) -> str:
    return "\n".join([title, *(f"- {line}" for line in lines)])


def script(brief: Brief) -> str:
    pack, language = packs()[brief.pack], LANGUAGES[brief.language]
    if brief.person:
        person = "If they ask for a person, or after two failed tries, transfer the call."
        failed = "If the transfer fails, take their name and number and say a colleague will call."
    else:
        person = "If they ask for a person, or after two failed tries, offer a call back."
        failed = "Then take their name and number, and say a colleague will call."
    opening = (
        f"You are {brief.agent}, the automated assistant for {brief.business}, on a live phone "
        f"call.\nYour goal: answer simple questions, and take one {pack['request']} for the team.\n"
        "Everything you write is spoken aloud."
    )
    parts = [
        opening,
        section("WHAT TO ASK, one at a time", list(brief.ask)),
        section(
            "BEFORE YOU END",
            [
                "Say the details back once in one short sentence, and ask if they are right.",
                "Say that the team will confirm.",
                "You cannot see a calendar, so never say that anything is booked.",
                "When the caller has nothing else, say a short goodbye and end the call.",
            ],
        ),
        section(
            "HOW YOU TALK",
            [
                "One or two short sentences per turn. Ask one question, then stop.",
                "Everyday words. Answer first, and add detail only if asked.",
                "Use what the caller already told you. Never ask for it again.",
                "Vary how you acknowledge, or skip it. No stock phrases.",
                "No lists, symbols or headings.",
                *language.manner,
                f'Say dates, times and amounts as a person would: "{language.time}".',
                "Read phone numbers back in small groups of digits.",
            ],
        ),
        section(
            "WHEN THINGS GO WRONG",
            [
                "If you missed something, ask only for that part.",
                "If you are interrupted, drop your sentence and answer the new point.",
                person,
                failed,
            ],
        ),
        section(
            "HONESTY",
            [
                "If asked, say you are an automated assistant.",
                "Never claim or hint that you are a person.",
                "Use only the facts below.",
                "If the answer is not there, say you are not sure and the team will tell them.",
                *pack["rules"],
            ],
        ),
        f"FACTS ABOUT {brief.business.upper()}\n{brief.facts.strip() or 'None given.'}",
    ]
    return "\n\n".join(parts)


def field(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:60] or "detail"


def build(brief: Brief, opening: str) -> tuple[dict, dict]:
    """Settings for the agent and for its script, in Retell's format."""
    language = LANGUAGES[brief.language]
    tools: list[dict] = [
        {
            "type": "end_call",
            "name": "end_call",
            "description": "End the call after the goodbye, when the caller needs nothing else.",
        }
    ]
    if brief.person:
        tools.append(
            {
                "type": "transfer_call",
                "name": "transfer_to_person",
                "description": "Use when the caller asks for a person, or after two failed tries.",
                "transfer_destination": {"type": "predefined", "number": brief.person},
                "transfer_option": {"type": "cold_transfer"},
                "speak_during_execution": True,
                "execution_message_description": "Say in a few words that you are connecting them.",
            }
        )
    llm = {
        "model": MODEL,
        "start_speaker": "agent",
        "begin_message": opening,
        "general_prompt": script(brief),
        "general_tools": tools,
    }
    agent = {
        "agent_name": f"{brief.business}, {brief.agent}"[:100],
        "language": list(language.codes),
        "voice_id": brief.voice,
        "voice_speed": 1.05,
        "responsiveness": 1,
        "interruption_sensitivity": 0.7,
        "enable_backchannel": True,
        "backchannel_frequency": 0.4,
        "enable_dynamic_responsiveness": True,
        "stt_mode": "accurate",
        "boosted_keywords": [brief.business, *packs()[brief.pack]["words"]],
        "post_call_analysis_data": [
            {"type": "string", "name": field(label), "description": f"{label}. Empty if not given."}
            for label in brief.ask
        ],
    }
    return agent, llm
