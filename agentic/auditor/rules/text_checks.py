"""Facts read from the document text that the 7-field card does not hold.

The card has no field for effective core potentials, relativistic Hamiltonians
or the spin state, so the metal rules look for them in the text. Each check
returns the sentence it found, so a finding can quote its evidence, or None.
"""
from __future__ import annotations

import re

# Names normalised by norm(): upper case, no spaces, ω written W.
DFT_FUNCTIONALS = {
    "B3LYP", "B3LYP*", "PBE0", "PBE", "BP86", "TPSSH", "TPSS", "M06-2X", "M06-L", "M06",
    "M05-2X", "CAM-B3LYP", "WB97X-D", "WB97XD", "WB97X", "WB97X-V", "WB97M-V", "B97-D",
    "B97D", "B97M-V", "BLYP", "PW91", "R2SCAN", "SCAN", "B2PLYP", "OPBE", "OLYP", "HSE06",
    "B3P86", "BHANDHLYP", "MN15", "REVPBE", "PW6B95", "LDA", "B3PW91", "PBE50", "HSE",
}
# Functionals fitted together with their own dispersion term (Chai and Head-Gordon 2008; Grimme 2006).
BUILTIN_DISPERSION = {"WB97X-D", "WB97XD", "B97-D", "B97D"}

ECP_RE = re.compile(
    r"\bECPs?\b|effective core potentials?|pseudopotentials?|LANL2DZ|LANL08|LanL2|\bSDD\b|"
    r"Stuttgart|ZORA|\bDKH\d?\b|Douglas[- –]Kroll|\bX2C\b|relativistic|\bDirac\b|-PP\b|"
    r"\bMWB\d+|\bMDF\d+|CRENB", re.I)
DEF2_RE = re.compile(r"\bdef2-", re.I)
SPIN_RE = re.compile(
    r"high[- ]spin|low[- ]spin|intermediate[- ]spin|spin[- ]states?|singlet|doublet|triplet|"
    r"quartet|quintet|sextet|septet|multiplicit(?:y|ies)|2S\s?\+\s?1|broken[- ]symmetry|"
    r"\bS\s?=\s?\d", re.I)
# "D3 symmetry" is a point group, not Grimme's D3: a symmetry word after D2/D3/D4 does not count.
_NOT_POINT_GROUP = r"(?![ -]?(?:symmetr|point[- ]group|axis|minimum|structure))"
DISPERSION_RE = re.compile(
    rf"\bD[34]\b{_NOT_POINT_GROUP}|D3\(BJ\)|D3BJ|GD3|dispersion[- ]correct|Grimme'?s? dispersion|VV10|"
    r"\bXDM\b|\bMBD\b|Tkatchenko", re.I)
_FUNC_RE = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(
    re.escape(f).replace("W", "[Wwω]") for f in sorted(DFT_FUNCTIONALS, key=len, reverse=True)) + r")(?![A-Za-z0-9])", re.I)


def norm(name: str) -> str:
    """Upper case, no spaces, ω as W: 'ωB97X-D' and 'wb97x-d' compare equal."""
    return name.replace("ω", "W").replace(" ", "").upper()


def _sentence(text: str, m: re.Match, width: int = 160) -> str:
    """The sentence around a regex match, about `width` characters each side at most."""
    left = max(text.rfind(". ", 0, m.start()) + 2, m.start() - width)
    right = text.find(". ", m.end())
    right = min(right + 1 if right != -1 else len(text), m.end() + width)
    return " ".join(text[left:right].split())


def first_sentence(pattern: re.Pattern, text: str) -> str | None:
    """The first sentence of `text` that matches `pattern`, or None."""
    m = pattern.search(text)
    return _sentence(text, m) if m else None


def ecp_or_relativistic(text: str) -> str | None:
    """Sentence that mentions an ECP or a relativistic treatment, or None."""
    return first_sentence(ECP_RE, text)


def def2_basis(text: str) -> str | None:
    """Sentence that mentions a def2 basis set (they carry ECPs for Z > 36), or None."""
    return first_sentence(DEF2_RE, text)


def spin_statement(text: str) -> str | None:
    """Sentence that states a spin state or a multiplicity, or None."""
    return first_sentence(SPIN_RE, text)


def dispersion_statement(text: str) -> str | None:
    """Sentence that mentions a dispersion correction, or None."""
    return first_sentence(DISPERSION_RE, text)


def functionals_mentioned(text: str) -> set[str]:
    """Distinct DFT functionals named in the text, normalised."""
    return {norm(m.group(1)) for m in _FUNC_RE.finditer(text)}


def is_dft(functional: str) -> bool:
    """True when the card's method is one of the known DFT functionals."""
    n = norm(functional)
    return any(n == f or n.startswith(f + "-D") or n.startswith(f + "(") for f in DFT_FUNCTIONALS)
