"""General rules: they run on every document, with or without a metal.

Each rule returns a Finding (the rule fails), a Skip (the rule does not apply,
with the reason) or None (the rule passes). The source of every rule is in
sources_verified.json, read through sources.source().
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import text_checks as T
from .context import AuditContext
from .models import Finding, Severity
from .sources import source


@dataclass
class Skip:
    """The rule did not apply to this document, and why."""

    reason: str


def finding(rule: str, name: str, severity: Severity, message: str, evidence: str, fix: str) -> Finding | Skip:
    """Build a Finding with the rule's verified source; without one the rule cannot fire."""
    src = source(rule)
    if src is None:
        return Skip("no verified source for this rule")
    return Finding(rule=rule, name=name, severity=severity, message=message,
                   evidence=evidence[:300], fix_hint=fix, source=src)


def g1_missing_charge(c: AuditContext) -> Finding | Skip | None:
    """G1: the total charge must be stated, or the calculation cannot be repeated."""
    if c.found("charge"):
        return None
    sev: Severity = "high" if c.metal.has_metal else "medium"
    return finding("G1", "missing_charge", sev,
                   "The total charge is not stated: the calculation cannot be repeated as reported.",
                   c.quote("charge"),
                   "State the total charge of every computed species (e.g. 'charge 0' or '[M]2+').")


def g2_missing_multiplicity(c: AuditContext) -> Finding | Skip | None:
    """G2: the spin multiplicity must be stated."""
    if c.found("multiplicity"):
        return None
    sev: Severity = "high" if c.metal.has_metal else "medium"
    return finding("G2", "missing_multiplicity", sev,
                   "The spin multiplicity is not stated in the card.",
                   c.quote("multiplicity"),
                   "State the multiplicity (2S+1) of every species, and the spin state of open-shell centres.")


def g3_no_dispersion(c: AuditContext) -> Finding | Skip | None:
    """G3: a DFT protocol needs a dispersion correction (or a functional that contains one)."""
    if not c.found("functional") or not T.is_dft(c.values["functional"]):
        return Skip("no DFT functional in the card")
    if T.norm(c.values["functional"]) in T.BUILTIN_DISPERSION or "-D" in T.norm(c.values["functional"]):
        return None
    if c.found("dispersion"):
        return None
    seen = T.dispersion_statement(c.body)
    if seen:   # the card missed it but the text has it: no finding, the extraction is the weak point
        return None
    return finding("G3", "no_dispersion", "medium",
                   f"No dispersion correction is reported for {c.values['functional']}.",
                   "dispersion: NOT_FOUND in the card, and no D3/D4/VV10 term found in the text",
                   f"Add D3(BJ) or D4 to {c.values['functional']}, or use a functional with built-in dispersion.")


MINIMAL = {"STO-3G", "STO-6G", "MINI", "MINIX", "3-21G", "MIDI"}
_TZ_RE = re.compile(r"TZ|TRIPLE|6-311|PVTZ|QZ", re.I)
_POL_RE = re.compile(r"\*|\(d|\(2d|POL|SVP|PVDZ|DZP", re.I)


def g4_basis_too_small(c: AuditContext) -> Finding | Skip | None:
    """G4: minimal and unpolarised basis sets are too small; final energies need triple zeta."""
    if not c.found("basis"):
        return Skip("no basis set in the card")
    b = c.values["basis"]
    if _TZ_RE.search(b):
        return None
    if T.norm(b) in MINIMAL:
        sev, msg = "high", f"{b} is a minimal basis set: errors become uncontrollable."
    elif not _POL_RE.search(b):
        sev, msg = "medium", f"{b} has no polarisation functions."
    else:
        sev, msg = "low", f"{b} is double zeta: acceptable for geometries, small for final energies."
    return finding("G4", "basis_too_small", sev, msg, c.quote("basis"),
                   "Use at least a polarised triple-zeta basis (e.g. def2-TZVP) for energies.")


def g5_dispersion_double_counting(c: AuditContext) -> Finding | Skip | None:
    """G5: adding D3/D4 to a functional fitted with its own dispersion term counts it twice."""
    if not c.found("functional"):
        return Skip("no functional in the card")
    if T.norm(c.values["functional"]) not in T.BUILTIN_DISPERSION:
        return Skip("the functional has no built-in dispersion term")
    if not c.found("dispersion") or not re.search(r"D3|D4|D2", c.values["dispersion"], re.I):
        return None
    return finding("G5", "dispersion_double_counting", "medium",
                   f"{c.values['functional']} already contains dispersion; adding "
                   f"{c.values['dispersion']} counts it twice.",
                   c.quote("dispersion"),
                   f"Drop the extra {c.values['dispersion']} term, or switch to a functional without one.")


GENERAL_RULES = [g1_missing_charge, g2_missing_multiplicity, g3_no_dispersion,
                 g4_basis_too_small, g5_dispersion_double_counting]
