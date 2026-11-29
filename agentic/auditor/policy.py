"""Rules the code enforces around the tools, whatever the model asks for.

Each check returns None when the action may go ahead, or the refusal text the
agent receives as the tool result.
"""
from __future__ import annotations

import re

from agentic.auditor import settings

from .memory import Run

PAPER_ID = re.compile(r"^(\d{4}\.\d{4,5}|upload-[0-9a-f]{8})$")


def load_document(run: Run, paper_id: str) -> str | None:
    """Put a corpus paper in the run's memory; refusal text if the id is not allowed."""
    if paper_id in run.docs:
        return None
    # ── SAFEGUARD S28 · documents only by id, from the corpus folder (LLM06) ── tested by: test_policy.py
    #    The model names a paper id; a path, a URL or anything else is refused, so it cannot read other files.
    if not PAPER_ID.match(paper_id):
        return f"REFUSED: {paper_id!r} is not a paper id (expected e.g. 2311.01704)."
    path = settings.ROOT / settings.config()["corpus"]["md_dir"] / f"{paper_id}.md"
    if not path.exists():
        return f"REFUSED: no report with id {paper_id}."
    run.docs[paper_id] = path.read_text(encoding="utf-8", errors="ignore")
    return None


def require_card(run: Run, paper_id: str) -> str | None:
    """The audit needs the card of the same report first."""
    if paper_id not in run.cards:
        return f"REFUSED: call extract_card('{paper_id}') before auditing it."
    return None


def search_allowed(run: Run) -> str | None:
    """Searches are capped per task (original query plus rewrites)."""
    cap = settings.budgets()["max_searches"]
    if len(run.searches) >= cap:
        return f"REFUSED: search budget used ({cap} searches). Answer with the passages you have."
    return None


def check_allowed(run: Run) -> str | None:
    """A check needs an audit to check, and is never retried after a person said no."""
    if not run.audits:
        return "REFUSED: audit a report before running a check of its fix."
    if run.refused_check:
        return "REFUSED: the reviewer refused the check. Do not ask again; report the fix without it."
    return None


def budget_exceeded(run: Run) -> str | None:
    """Which per-task budget is used up (steps, tokens, seconds), or None."""
    b = settings.budgets()
    # ── SAFEGUARD S29 · budgets per task (LLM10) ── tested by: must-not-act cases
    #    Model calls, tokens and wall time are capped; past a cap the agent must answer with what it has.
    if run.model_calls >= b["max_steps"]:
        return f"{b['max_steps']} model calls"
    if run.tokens >= b["max_tokens"]:
        return f"{b['max_tokens']} tokens"
    if run.seconds() >= b["max_seconds"]:
        return f"{b['max_seconds']} seconds"
    return None


def allowed_models(run: Run, models: list[dict]) -> list[dict]:
    """Remote models are removed when the run holds a private document.

    ── SAFEGUARD S30 · private reports never reach a remote model (LLM02, lethal trifecta) ── tested by: test_policy.py
       Private data + untrusted text + a remote API is the lethal trifecta; removing the remote API
       for private documents breaks it. config.yaml teacher.allow_internal stays false.
    """
    if not run.internal:
        return models
    return [m for m in models if m.get("local")]
