"""Everything a rule needs, computed once per audit: card values, text facts, metal profile."""
from __future__ import annotations

from dataclasses import dataclass, field

from app.schema import NOT_FOUND, MethodCard

from . import text_checks as T
from .metals import body_text, detect_metals
from .models import MetalProfile
from .plausibility import implausible

FIELDS = ("functional", "basis", "dispersion", "solvation", "charge", "multiplicity", "software")


@dataclass
class AuditContext:
    """The card, the document body and the facts the rules read from them."""

    paper_id: str
    values: dict[str, str]
    quotes: dict[str, str]
    body: str
    metal: MetalProfile
    functionals_in_text: set[str] = field(default_factory=set)
    warnings: list[str] = field(default_factory=list)

    def found(self, name: str) -> bool:
        """True when the card has a value for this field."""
        return self.values.get(name, NOT_FOUND) != NOT_FOUND

    def has_method(self) -> bool:
        """True when the card names an electronic-structure method or a basis set."""
        return self.found("functional") or self.found("basis")

    def quote(self, name: str) -> str:
        """The citation of a field, or a note that the card has none."""
        return self.quotes.get(name) or f"{name}: NOT_FOUND in the card"


def build_context(card: MethodCard, markdown: str) -> AuditContext:
    """Assemble the audit context of one document from its card and its text."""
    values, quotes, warnings = {}, {}, []
    for name in FIELDS:
        f = getattr(card, name)
        # ── SAFEGUARD S24 · a card value in the wrong field is not trusted (LLM09) ── tested by: test_rules.py
        #    "LANL2DZ" as a dispersion or "PySCF" as a basis set is treated as missing and shown as a warning.
        if f.value != NOT_FOUND and implausible(name, f.value):
            warnings.append(f"{name}: the extracted value {f.value!r} does not look like a {name}; treated as missing")
            values[name] = NOT_FOUND
            continue
        values[name] = f.value
        if f.citation is not None:
            quotes[name] = f.citation.quote
    body = body_text(markdown)
    return AuditContext(paper_id=card.paper_id, values=values, quotes=quotes, body=body,
                        metal=detect_metals(markdown),
                        functionals_in_text=T.functionals_mentioned(body), warnings=warnings)
