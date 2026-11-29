"""Run the rules on one document: general rules always, metal rules when a metal is found."""
from __future__ import annotations

from app.schema import MethodCard

from .context import build_context
from .general import GENERAL_RULES, Skip
from .metal_rules import METAL_RULES
from .models import AuditResult, Finding

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def rule_id(rule) -> str:
    """'g3_no_dispersion' -> 'G3'."""
    return rule.__name__.split("_")[0].upper()


def audit(card: MethodCard, markdown: str) -> AuditResult:
    """Audit the protocol card of a document against the sourced rules."""
    ctx = build_context(card, markdown)
    rules = list(GENERAL_RULES)
    skipped: dict[str, str] = {}
    if ctx.metal.has_metal:
        rules += METAL_RULES
    else:
        skipped.update({rule_id(r): "no metal centre detected" for r in METAL_RULES})
    findings: list[Finding] = []
    for rule in rules:
        out = rule(ctx)
        if isinstance(out, Skip):
            skipped[rule_id(rule)] = out.reason
        elif out is not None:
            findings.append(out)
    findings.sort(key=lambda f: (SEVERITY_ORDER[f.severity], f.rule))
    return AuditResult(paper_id=card.paper_id, metal=ctx.metal, findings=findings,
                       rules_run=[rule_id(r) for r in rules if rule_id(r) not in skipped],
                       rules_skipped=skipped, card_warnings=ctx.warnings)
