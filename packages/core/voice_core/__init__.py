"""Common format for calls and findings. Depends on nothing else in this repository."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Turn:
    """One stretch of speech. Times are seconds from the start of the recording."""

    speaker: str  # "agent" or "caller"
    start: float
    end: float
    text: str = ""


@dataclass(frozen=True)
class Call:
    id: str
    version: str
    turns: list[Turn]

    def by(self, speaker: str) -> list[Turn]:
        return sorted((t for t in self.turns if t.speaker == speaker), key=lambda t: t.start)


@dataclass(frozen=True)
class Finding:
    """A problem at one moment in a call."""

    kind: str
    start: float
    end: float
    evidence: str


@dataclass(frozen=True)
class Report:
    call_id: str
    version: str
    metrics: dict[str, float | int | None]
    findings: list[Finding] = field(default_factory=list)


@dataclass(frozen=True)
class Change:
    """One suggested edit to an agent."""

    id: str
    part: str  # "agent" for voice and timing settings, "llm" for the script
    setting: str
    action: str  # "set" replaces the value, "add" puts text at the end of it
    before: str | float | None
    after: str | float
    why: str
