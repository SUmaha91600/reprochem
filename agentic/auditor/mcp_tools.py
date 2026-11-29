"""The Auditor's tools on the ReproChem MCP server (server.py calls register()).

    audit_protocol    read   report (+ card) -> sourced findings
    search_protocols  read   query -> method passages of similar systems in the corpus
    run_check         write  protocol + model system -> small PySCF check (only with --allow-write)
"""
from __future__ import annotations

from typing import Annotated

from fastmcp import FastMCP
from mcp_types import ToolAnnotations
from pydantic import Field

from agentic.auditor import settings  # noqa: F401  (points the extraction at the local student)
from agentic.auditor.rules import audit
from agentic.auditor.rules.models import AuditResult
from app.schema import MethodCard
from app.tool_schemas import TOOLS, Passage, RunCheckOutput, SearchProtocolsOutput

DESCRIPTIONS = {t["name"]: t["description"] for t in TOOLS}
READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)


def audit_protocol(paper_id: Annotated[str, Field(min_length=1)],
                   markdown: Annotated[str | None, Field(min_length=1)] = None,
                   card: MethodCard | None = None) -> AuditResult:
    """Audit a report; without markdown, the corpus report of that id; without a card, the student extracts it."""
    if markdown is None:
        from agentic.auditor.corpus import read_paper
        markdown = read_paper(paper_id)
    if card is None:
        from agentic.auditor.extraction import extract_card
        card, _ = extract_card(markdown, paper_id)
    return audit(card, markdown)


def search_protocols(query: Annotated[str, Field(min_length=3, max_length=300)],
                     metal: Annotated[str | None, Field(pattern=r"^[A-Z][a-z]?$")] = None,
                     exclude_paper: str | None = None,
                     k: Annotated[int, Field(ge=1, le=5)] = 3) -> SearchProtocolsOutput:
    """Method passages of the corpus for a query, optionally restricted to papers with a metal."""
    from agentic.auditor.corpus import search
    return SearchProtocolsOutput(passages=[Passage(**p) for p in search(query, k, metal, exclude_paper)])


def run_check(functional: Annotated[str, Field(min_length=1, max_length=40)],
              basis: Annotated[str, Field(min_length=1, max_length=40)],
              charge: Annotated[int, Field(ge=-20, le=20)],
              multiplicity: Annotated[int, Field(ge=1, le=20)],
              smiles: Annotated[str, Field(min_length=1, max_length=200)],
              dispersion: Annotated[str | None, Field(max_length=20)] = None) -> RunCheckOutput:
    """Small PySCF single point of a protocol on a model system."""
    from agentic.auditor.check import run_check as run
    return RunCheckOutput(**run(functional, basis, charge, multiplicity, smiles, dispersion))


def register(mcp: FastMCP, allow_write: bool) -> None:
    """Add the Auditor tools to the server; the write tool only when the server allows writes."""
    mcp.tool(name="audit_protocol", description=DESCRIPTIONS["audit_protocol"], annotations=READ)(audit_protocol)
    mcp.tool(name="search_protocols", description=DESCRIPTIONS["search_protocols"], annotations=READ)(search_protocols)
    if allow_write:
        mcp.tool(name="run_check", description=DESCRIPTIONS["run_check"], annotations=WRITE)(run_check)
