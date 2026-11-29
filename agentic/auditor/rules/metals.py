"""Deterministic metal detector: does the document compute a system with a metal centre?

Scope: d-block metals, lanthanides, actinides and the heavy p-block metals
(Tl, Pb, Bi, Po), the elements where spin state, effective core potentials or a
relativistic treatment change the result. Main-group metals (Li, Na, Mg, Al...)
are out of scope.

A bare symbol is never enough ("U" is also a unit, "W4" a benchmark, "gold
standard" an idiom): each count needs a chemical context, such as an oxidation
state Fe(II), a bracket [PoCl, a formula TiO2, or a word "Ru complex".
The reference list is cut off first, so a cited title does not count.
"""
from __future__ import annotations

import re

from .models import MetalProfile

BLOCKS = {
    "3d": "Sc Ti V Cr Mn Fe Co Ni Cu Zn",
    "4d": "Y Zr Nb Mo Tc Ru Rh Pd Ag Cd",
    "5d": "Hf Ta W Re Os Ir Pt Au Hg",
    "4f": "La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu",
    "5f": "Ac Th Pa U Np Pu Am",
    "6p": "Tl Pb Bi Po",
}
BLOCK_OF = {sym: block for block, syms in BLOCKS.items() for sym in syms.split()}
NAMES = {
    "scandium": "Sc", "titanium": "Ti", "vanadium": "V", "chromium": "Cr", "manganese": "Mn",
    "iron": "Fe", "cobalt": "Co", "nickel": "Ni", "copper": "Cu", "zinc": "Zn",
    "zirconium": "Zr", "molybdenum": "Mo", "ruthenium": "Ru", "rhodium": "Rh", "palladium": "Pd",
    "cadmium": "Cd", "hafnium": "Hf", "tungsten": "W", "rhenium": "Re", "osmium": "Os",
    "iridium": "Ir", "platinum": "Pt", "uranyl": "U", "uranium": "U", "thorium": "Th",
    "plutonium": "Pu", "polonium": "Po", "lanthanum": "La", "cerium": "Ce", "europium": "Eu",
    "gadolinium": "Gd",
}
# gold, silver and mercury count only next to a chemical word ("gold standard" is an idiom).
CONTEXT_WORDS = (r"(?:centers?|centres?|atoms?|ions?|complex(?:es)?|clusters?|sites?|surfaces?|"
                 r"dopants?|doped|based|containing|catalysts?|nanoparticles?|nanoclusters?|slabs?|oxides?|porphyrins?)")
MIN_EVIDENCE = 3           # matches needed before a document counts as metal-containing
_SYM = "|".join(sorted(BLOCK_OF, key=len, reverse=True))
_ROMAN = r"(?:0|I|II|III|IV|V|VI|VII|VIII)"
_SINGLE = "U|V|W|Y"   # one-letter symbols, also units, labels or Roman numerals
_TWO = "|".join(s for s in sorted(BLOCK_OF, key=len, reverse=True) if len(s) == 2)
# A formula partner that is a common element counts alone (ZnS, CdSe, TiO); a rarer
# one needs a digit after it (HoF is a heat of formation, TiB a tebibyte, TiB2 a compound).
# Not followed by a capital that starts a word: MoSE_path5 is a descriptor name.
_FORMULA = r"(?:(?:O|S|Cl|Br|Se)(?![a-z])|(?:F|B|I|N|P)(?=_?\{?\d))(?![A-Z][A-Z_])"
PATTERNS = [
    re.compile(rf"(?<![A-Za-z])({_SYM})\s?\({_ROMAN}\)"),                      # Fe(II)
    re.compile(rf"(?<![A-Za-z])({_TWO})(?:<sup>|\^\{{?|_?\$?\^)?\d?[+−-](?:</sup>)?(?![A-Za-z])"),  # Fe2+
    re.compile(rf"\[({_SYM})(?=[A-Z(])"),                                     # [PoCl, [Fe(
    re.compile(rf"(?<![A-Za-z])({_TWO})(?:_?\{{?\d+\}}?)?{_FORMULA}"),          # TiO2, FeS, CdSe
    re.compile(rf"(?<![A-Za-z])({_TWO})[–-](?:N|O|S|C)\d?\b"),                 # Fe–N4
    re.compile(rf"(?<![A-Za-z])({_SYM})[ -]{CONTEXT_WORDS}\b"),                 # Ru complex, U atom
    re.compile(rf"(?<![A-Za-z])({_TWO})\d+(?=[A-Z\s,.;:)]|$)"),                 # Cu4, Mn4CaO5
    # The next cell must hold a number: |**Mo**|**del is a word the PDF converter split.
    re.compile(rf"\|\s*\**({_TWO})\**\s*\|\s*[\d−+-]"),                     # a table row |Fe|157.5
]
# Lower case or capitalised only: "ZINC" is a database, not zinc.
NAME_RE = re.compile(r"\b(" + "|".join(f"[{n[0]}{n[0].upper()}]{n[1:]}" for n in NAMES) + r")\b")
IDIOM_RE = re.compile(rf"\b(gold|silver|mercury)\s{CONTEXT_WORDS}\b", re.I)
IDIOM_SYM = {"gold": "Au", "silver": "Ag", "mercury": "Hg"}
REFERENCES_RE = re.compile(r"\n\s*#*\s*\**\s*(?:References|Bibliography|REFERENCES|Notes and references)\b")
# A line that looks like a reference entry (a DOI, a bold volume number) is dropped too,
# for papers whose list has no heading.
REF_LINE_RE = re.compile(r"doi[:.]|https?://doi|\*\*\d+\*\*\s*[,(]|\bet al\.,|Coord\. Chem\. Rev|J\. Chem\. Phys\.")


def body_text(markdown: str) -> str:
    """The document without its reference list (only cut in the second half, never the abstract)."""
    for m in REFERENCES_RE.finditer(markdown):
        if m.start() > len(markdown) * 0.4:
            markdown = markdown[: m.start()]
            break
    return "\n".join(line for line in markdown.splitlines() if not REF_LINE_RE.search(line))


def _sentence(text: str, start: int, end: int, width: int = 160) -> str:
    """The sentence around a match, cut to about `width` characters."""
    left = max(text.rfind(". ", 0, start) + 2, start - width)
    right = text.find(". ", end)
    right = min(right + 1 if right != -1 else len(text), end + width)
    return " ".join(text[left:right].split())


def _matches(text: str) -> list[tuple[str, int, int]]:
    """Every (symbol, start, end) with a chemical context."""
    found = [(m.group(1), m.start(), m.end()) for p in PATTERNS for m in p.finditer(text)]
    found += [(NAMES[m.group(1).lower()], m.start(), m.end()) for m in NAME_RE.finditer(text)]
    found += [(IDIOM_SYM[m.group(1).lower()], m.start(), m.end()) for m in IDIOM_RE.finditer(text)]
    return found


def detect_metals(markdown: str) -> MetalProfile:
    """Metal profile of a document: elements with their evidence count and first sentence."""
    text = body_text(markdown)
    counts: dict[str, int] = {}
    evidence: dict[str, str] = {}
    for sym, start, end in _matches(text):
        counts[sym] = counts.get(sym, 0) + 1
        evidence.setdefault(sym, _sentence(text, start, end))
    # An element seen once is noise (a passing mention); keep the ones seen at least twice.
    kept = {s: n for s, n in counts.items() if n >= 2}
    has_metal = sum(kept.values()) >= MIN_EVIDENCE
    blocks = sorted({BLOCK_OF[s] for s in kept}) if has_metal else []
    return MetalProfile(has_metal=has_metal, elements=kept if has_metal else {},
                        blocks=blocks, evidence={s: evidence[s] for s in kept} if has_metal else {})
