"""Memory of the Auditor, on the S4 design (agentic/S4_strategy_memory/memory.py).

Short-term  Run: what one request has read, found, searched, asked and spent.
            It lives in the process and is dropped when the request ends;
            nothing about a report is kept afterwards.
Long-term   Lessons: agentic/auditor/lessons.md, procedural lessons only
            (how to use the tools, how to read a protocol), never a report,
            a card or a result. A person confirms each new lesson.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from agentic.S4_strategy_memory.memory import Journal, Lessons

LESSONS_FILE = Path(__file__).with_name("lessons.md")


@dataclass
class Run:
    """Short-term memory of one request."""

    request: str
    docs: dict[str, str] = field(default_factory=dict)          # paper_id -> markdown
    internal: set[str] = field(default_factory=set)             # paper ids of private documents
    cards: dict[str, dict] = field(default_factory=dict)        # paper_id -> card (model_dump)
    audits: dict[str, dict] = field(default_factory=dict)       # paper_id -> AuditResult (model_dump)
    searches: list[dict] = field(default_factory=list)          # {query, metal, passages}
    checks: list[dict] = field(default_factory=list)            # {params, approved, result}
    journal: Journal = field(default_factory=Journal)
    # Policy refusals ({after, tool, reason}): they never reach a tool, so the journal, which counts the
    # calls that ran, has no line for them; `after` is the journal length when the refusal happened.
    refusals: list[dict] = field(default_factory=list)
    model_calls: int = 0
    tokens: int = 0
    reflections: int = 0
    started: float = field(default_factory=time.time)

    @property
    def passage_ids(self) -> set[str]:
        """Every corpus passage the searches of this run returned."""
        return {p["passage_id"] for s in self.searches for p in s["passages"]}

    @property
    def refused_check(self) -> bool:
        """True once a person has refused a check in this run."""
        return any(c["approved"] is False for c in self.checks)

    def seconds(self) -> float:
        """Wall time since the request started."""
        return round(time.time() - self.started, 1)


def lessons() -> Lessons:
    """The Auditor's lesson file (same format and limits as the S4 agent)."""
    return Lessons(path=LESSONS_FILE)
