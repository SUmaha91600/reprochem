"""Pydantic schemas for ReproChem's agent tools.

The first three (S2) serve the extraction agent. The last three serve the
ReproChem Auditor (agentic/auditor/): audit_protocol and search_protocols read,
run_check writes (it runs PySCF) and needs a person's approval first.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from agentic.auditor.rules.models import AuditResult

from .schema import JobSpec, MethodCard


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ── Tool parameters ────────────────────────────────────────────────

class ParseDocumentParams(StrictModel):
    markdown: str = Field(min_length=1, description="Document content in Markdown.")
    paper_id: str = Field(min_length=1, description="Document identifier.")


class ExtractMethodCardParams(ParseDocumentParams):
    mode: Literal["bm25", "dense", "hybrid", "rerank"] = "rerank"


class CompileAndValidateParams(StrictModel):
    card: MethodCard
    molecule_smiles: str = Field(min_length=1)
    n_heavy_atoms: int = Field(ge=0)


# ── Structured outputs ─────────────────────────────────────────────

class ChunkOutput(StrictModel):
    id: str
    text: str
    section: str | None = None


class ParsedDocumentOutput(StrictModel):
    paper_id: str
    chunks: list[ChunkOutput]


class ExtractMethodCardOutput(StrictModel):
    card: MethodCard
    missing: list[str]
    effective_mode: str


class ValidationOutput(StrictModel):
    accepted: bool
    reason: str | None = None
    note: str | None = None
    converged: bool | None = None
    script: str | None = None
    log: str | None = None


class CompileAndValidateOutput(StrictModel):
    spec: JobSpec | None
    compile_note: str
    validation: ValidationOutput | None = None


# ── Auditor tools: parameters and outputs ─────────────────────────

class AuditProtocolParams(StrictModel):
    paper_id: str = Field(min_length=1, description="Document identifier; alone, a corpus report id.")
    markdown: str | None = Field(default=None, min_length=1, description="Document content; read from the corpus if absent.")
    card: MethodCard | None = Field(default=None, description="Card from extract_method_card; extracted if absent.")


class SearchProtocolsParams(StrictModel):
    query: str = Field(min_length=3, max_length=300, description="What to look for, in protocol words.")
    metal: str | None = Field(default=None, pattern=r"^[A-Z][a-z]?$",
                              description="Element symbol: keep only corpus papers with this metal.")
    exclude_paper: str | None = Field(default=None, description="The audited report, left out of the results.")
    k: int = Field(default=3, ge=1, le=5)


class Passage(StrictModel):
    paper_id: str
    title: str
    passage_id: str
    score: float
    text: str


class SearchProtocolsOutput(StrictModel):
    passages: list[Passage]


class RunCheckParams(StrictModel):
    functional: str = Field(min_length=1, max_length=40)
    basis: str = Field(min_length=1, max_length=40)
    charge: int = Field(ge=-20, le=20)
    multiplicity: int = Field(ge=1, le=20)
    smiles: str = Field(min_length=1, max_length=200, description="Small model system, at most 12 heavy atoms.")
    dispersion: str | None = Field(default=None, max_length=20)


class RunCheckOutput(StrictModel):
    accepted: bool
    reason: str | None = None
    note: str | None = None
    converged: bool | None = None
    log: str | None = None
    heavy_atoms: int | None = None
    spec: JobSpec | None = None
    dispersion_not_evaluated: str | None = None


# ── JSON tool schemas ──────────────────────────────────────────────

TOOLS = [
    {
        "name": "parse_document",
        "access": "read",
        "description": (
            "Split a Markdown chemistry document into section-based passages "
            "for retrieval."
        ),
        "parameters": ParseDocumentParams.model_json_schema(),
        "output": ParsedDocumentOutput.model_json_schema(),
    },
    {
        "name": "extract_method_card",
        "access": "read",
        "description": (
            "Extract the seven computational chemistry settings with citations. "
            "Use NOT_FOUND rather than guessing when a setting is absent."
        ),
        "parameters": ExtractMethodCardParams.model_json_schema(),
        "output": ExtractMethodCardOutput.model_json_schema(),
    },
    {
        "name": "compile_and_validate_job",
        "access": "write",
        "description": (
            "Compile a cited method card into a validated PySCF job specification "
            "and check whether the calculation runs. Missing or unsupported "
            "required settings must block compilation."
        ),
        "parameters": CompileAndValidateParams.model_json_schema(),
        "output": CompileAndValidateOutput.model_json_schema(),
    },
    {
        "name": "audit_protocol",
        "access": "read",
        "description": (
            "Audit the computational protocol of a report against sourced rules: 5 general "
            "rules on every document, 3 metal rules when a metal centre is detected. Each "
            "finding cites its evidence and the paper or guideline behind the rule."
        ),
        "parameters": AuditProtocolParams.model_json_schema(),
        "output": AuditResult.model_json_schema(),
    },
    {
        "name": "search_protocols",
        "access": "read",
        "description": (
            "Search the corpus for the protocols used on similar systems (BM25 over method "
            "passages). Rewrite the query when the passages do not answer the question."
        ),
        "parameters": SearchProtocolsParams.model_json_schema(),
        "output": SearchProtocolsOutput.model_json_schema(),
    },
    {
        "name": "run_check",
        "access": "write",
        "description": (
            "Run a small PySCF single point of a protocol on a model system (at most 12 heavy "
            "atoms) to check that it is valid and converges. Uses compute: the caller must get a "
            "person's approval before each call (the Auditor asks inside the tool, n8n in a "
            "wait-for-approval step)."
        ),
        "parameters": RunCheckParams.model_json_schema(),
        "output": RunCheckOutput.model_json_schema(),
    },
]


OUTPUT_MODELS = {
    "parse_document": ParsedDocumentOutput,
    "extract_method_card": ExtractMethodCardOutput,
    "compile_and_validate_job": CompileAndValidateOutput,
    "audit_protocol": AuditResult,
    "search_protocols": SearchProtocolsOutput,
    "run_check": RunCheckOutput,
}


def validate_tool_output(tool_name: str, payload: dict) -> BaseModel:
    """Validate a tool result against its Pydantic output model."""
    try:
        model = OUTPUT_MODELS[tool_name]
    except KeyError as exc:
        raise ValueError(f"Unknown tool: {tool_name}") from exc
    return model.model_validate(payload)
