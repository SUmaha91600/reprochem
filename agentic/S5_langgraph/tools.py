"""ReproChem tools for the LangGraph agent.

Each tool calls the MCP server of S3 (server.py). The documents and the method
cards stay in this process (short-term memory of one run): the model only
sends a paper_id, never the whole paper.
"""
from __future__ import annotations

import asyncio
import json
import re
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
from pathlib import Path
from threading import Lock

from fastmcp import Client
from langchain_core.tools import tool

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "agentic/S4_strategy_memory"))

import reflect as R  # noqa: E402  (S4: passage filter, pipeline helpers)
from app.tracing import observe  # noqa: E402
from server import mcp as mcp_server  # noqa: E402

P = R.P
MAX_ATTEMPTS = 3
FIELDS = ("task", "functional", "basis", "dispersion", "solvation", "charge",
          "multiplicity", "software")


@dataclass
class RequestState:
    documents: dict[str, str]
    cards: dict[str, dict] = field(default_factory=dict)
    attempts: dict[str, int] = field(default_factory=dict)
    user_settings: dict[str, str] = field(default_factory=dict)
    attempt_lock: Lock = field(default_factory=Lock, repr=False)


_state: ContextVar[RequestState] = ContextVar("reprochem_request_state")


@contextmanager
def request_context(request_text: str):
    token = _state.set(RequestState(documents={"request": request_text}))
    try:
        yield
    finally:
        _state.reset(token)


def doc(paper_id: str) -> str:
    documents = _state.get().documents
    if paper_id not in documents:
        if not re.fullmatch(r"[\w.-]+", paper_id):
            raise ValueError("invalid paper id")
        path = ROOT / "data/papers/md" / f"{paper_id}.md"
        if not path.is_file():
            raise ValueError(f"unknown paper_id {paper_id!r}")
        documents[paper_id] = path.read_text(encoding="utf-8")
    return documents[paper_id]


def mcp(name: str, args: dict) -> dict:
    """One MCP call. A tool error comes back as {"error": ...} for the model to read."""
    async def call():
        async with Client(mcp_server) as client:
            return (await client.call_tool(name, args)).structured_content
    try:
        with observe(f"mcp.{name}", "mcp") as event:
            result = asyncio.run(call())
            if event is not None:
                event.output = {"has_structured_result": bool(result)}
            return result
    except Exception as err:                                    # noqa: BLE001
        return {"error": f"{type(err).__name__}: {str(err)[:300]}"}


def values(card: dict) -> dict:
    return {name: card[name] if name == "task" else card[name]["value"] for name in FIELDS}


def traced_tool(function):
    @wraps(function)
    def traced(*args, **kwargs):
        paper = kwargs.get("paper_id", args[0] if args else None)
        with observe(function.__name__, "tool", input_summary={"source": "request" if paper == "request" else "paper"}) as event:
            result = function(*args, **kwargs)
            if event is not None:
                failed = result.startswith("ERROR:")
                event.output = {"outcome": "failed" if failed else "finished"}
                if failed:
                    event.error = "ToolFailure"
            return result

    return tool(traced)


@traced_tool
def extract_method_card(paper_id: str) -> str:
    """Read tool. Extract the computational settings of a paper (or of the user's
    message, paper_id "request") with cited quotes. NOT_FOUND means the text does
    not give the value."""
    out = mcp("extract_method_card", {"markdown": doc(paper_id), "paper_id": paper_id, "mode": "bm25"})
    if "error" in out:
        return f"ERROR: {out['error']}"
    _state.get().cards[paper_id] = out["card"]
    return json.dumps({"card": values(out["card"]), "missing": out["missing"]})


@traced_tool
def read_method_passages(paper_id: str) -> str:
    """Read tool. Return the passages of a paper that talk about the calculation
    settings (functional, basis, dispersion, solvation, charge, software)."""
    out = mcp("parse_document", {"markdown": doc(paper_id), "paper_id": paper_id})
    if "error" in out:
        return f"ERROR: {out['error']}"
    chunks = out["chunks"]
    return R.method_passages(chunks, _state.get().cards.get(paper_id, {}), max_words=1200) or "(no method passage)"


@traced_tool
def correct_field(paper_id: str, field: str, value: str, quote: str) -> str:
    """Correct one field of the extracted card. quote must be a sentence copied
    word for word from the paper, and it must contain the value (except for task)."""
    cards = _state.get().cards
    if paper_id not in cards:
        return "ERROR: call extract_method_card first"
    if field not in FIELDS:
        return f"ERROR: unknown field {field}"
    if field in ("charge", "multiplicity"):
        return "ERROR: charge and multiplicity come from the user: use set_user_molecule"
    if field == "task" and value not in ("single_point", "geometry_optimisation"):
        return "ERROR: task is single_point or geometry_optimisation"
    if field == "solvation":
        value = P.literal_solvation(value, quote)
    citation = P.correction_citation(P.parse(doc(paper_id), paper_id), field, value, quote)
    if citation is None:
        return "ERROR: no cited passage supports that value"
    card = cards[paper_id]
    if field == "task":
        card["task"] = value
        card["task_citation"] = citation.model_dump()
    else:
        card[field] = {"value": value, "citation": citation.model_dump()}
    return f"OK: {field} = {value}"


@traced_tool
def set_user_molecule(paper_id: str, charge: int, multiplicity: int) -> str:
    """Set the charge and multiplicity of the USER's molecule, only when the user
    gave them (a singlet is multiplicity 1). Never take them from the paper."""
    state = _state.get()
    request = state.documents["request"].lower()
    spin_names = {1: "singlet", 2: "doublet", 3: "triplet", 4: "quartet", 5: "quintet"}
    charges = re.findall(r"\bcharge\s*(?:[:=]\s*)?([+-]?\d+)(?!\d|\.\d)", request)
    spins = re.findall(r"\bmultiplicity\s*(?:[:=]\s*)?(\d+)(?!\d|\.\d)", request)
    charge_given = charge in map(int, charges)
    spin_given = multiplicity in map(int, spins)
    spin_name = spin_names.get(multiplicity)
    if not (charge_given or (charge == 0 and re.search(r"\bneutral\b", request))):
        return "ERROR: the request does not explicitly provide that charge"
    if not (spin_given or (spin_name and re.search(rf"\b{spin_name}\b", request))):
        return "ERROR: the request does not explicitly provide that multiplicity"
    state.user_settings.update(charge=str(charge), multiplicity=str(multiplicity))
    return "OK: kept for this request"


@traced_tool
def compile_and_validate_job(paper_id: str, molecule_smiles: str, n_heavy_atoms: int) -> str:
    """WRITE tool: compile the card of paper_id into a PySCF job and run it on the
    molecule. 3 attempts per paper at most."""
    state = _state.get()
    if paper_id not in state.cards:
        return "ERROR: call extract_method_card first"
    if not state.user_settings:
        return "ERROR: the job needs charge and multiplicity from the user"
    with state.attempt_lock:
        if state.attempts.get(paper_id, 0) >= MAX_ATTEMPTS:
            return "ERROR: no attempt left. Stop and explain the problem to the user."
        state.attempts[paper_id] = state.attempts.get(paper_id, 0) + 1
    card = state.cards[paper_id].copy()
    for name, value in state.user_settings.items():
        card[name] = {"value": value, "citation": None, "source": "user"}
    out = mcp("compile_and_validate_job", {"card": card, "molecule_smiles": molecule_smiles,
                                           "n_heavy_atoms": n_heavy_atoms})
    if "error" in out:
        return f"ERROR: {out['error']}"
    if out.get("spec") is None:
        note = out["compile_note"]
        if note.startswith("unsupported"):
            return json.dumps({"status": "unsupported_protocol", "reason": note})
        return f"ERROR: compile failed: {note}"
    v = out.get("validation") or {}
    if not v.get("accepted", True):
        return f"ERROR: job refused: {v.get('reason')}"
    if v.get("converged") is False:
        return f"ERROR: PySCF did not converge: {(v.get('log') or '')[-300:]}"
    return json.dumps({"spec": out["spec"], "status": v.get("status"), "converged": v.get("converged"),
                       "note": out.get("compile_note"), "reason": v.get("log") if v.get("converged") is None else None})


TOOLS = [extract_method_card, read_method_passages, correct_field, set_user_molecule,
         compile_and_validate_job]
