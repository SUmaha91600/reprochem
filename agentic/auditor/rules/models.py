"""Typed results of the audit: the metal profile of a document and the findings."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .sources import Source

Severity = Literal["high", "medium", "low"]
Block = Literal["3d", "4d", "5d", "4f", "5f", "6p"]


class MetalProfile(BaseModel):
    """Which metals a document contains, and the sentence that shows each one."""

    model_config = ConfigDict(extra="forbid")

    has_metal: bool
    elements: dict[str, int] = Field(default_factory=dict, description="symbol -> evidence count")
    blocks: list[Block] = Field(default_factory=list)
    evidence: dict[str, str] = Field(default_factory=dict, description="symbol -> first sentence")

    @property
    def heavy(self) -> list[str]:
        """Elements beyond Kr among the metals found (4d, 5d, 4f, 5f, 6p)."""
        from .metals import BLOCK_OF
        return [e for e in self.elements if BLOCK_OF[e] != "3d"]

    @property
    def open_shell_3d(self) -> list[str]:
        """3d metals that can have several spin states (Zn is d10 and left out)."""
        from .metals import BLOCK_OF
        return [e for e in self.elements if BLOCK_OF[e] == "3d" and e != "Zn"]


class Finding(BaseModel):
    """One failed rule: what is wrong, the evidence in the document, the source of the rule."""

    model_config = ConfigDict(extra="forbid")

    rule: str = Field(description="rule id, e.g. G3 or M2")
    name: str
    severity: Severity
    message: str
    evidence: str = Field(description="what in the card or the document triggered the rule")
    fix_hint: str = Field(description="what a corrected protocol would contain")
    source: Source


class AuditResult(BaseModel):
    """Output of the audit tool: the metal profile, the findings and the rules that ran."""

    model_config = ConfigDict(extra="forbid")

    paper_id: str
    metal: MetalProfile
    findings: list[Finding]
    rules_run: list[str]
    rules_skipped: dict[str, str] = Field(default_factory=dict, description="rule id -> why it did not apply")
    card_warnings: list[str] = Field(default_factory=list, description="card values not trusted by the rules")
