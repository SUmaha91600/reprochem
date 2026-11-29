"""Does an extracted value look like the field it was put in?

The student is right on 71% of fields (docs/results.md), so some card values sit
in the wrong field ("LANL2DZ" given as the dispersion, "PySCF" as the basis set).
A rule that trusted them would pass or fail for the wrong reason. A value that
fails this check is treated as missing and reported as a card warning.
"""
from __future__ import annotations

import re

PATTERNS = {
    # "631G(d)" is how some papers write 6-31G(d): the hyphen is optional (S9 run B5).
    "basis": re.compile(r"STO|\d-?\d+\+*G|3-21|def2|cc-p|aug-|TZ|DZ|QZ|SV|LANL|SDD|pob|ANO|Sapporo|"
                        r"x2c|jun-|pc-\d|MIDI|MINI|plane[- ]?wave|PAW|NAO|Slater|STO|ECP", re.I),
    "dispersion": re.compile(r"D2|D3|D4|BJ|VV10|XDM|MBD|\bTS\b|-D\b|dispersion|Grimme|none", re.I),
    "charge": re.compile(r"^\s*[+\-−]?\s?\d+\s?[+\-−]?\s*$|neutral|cation|anion|[+\-−]\s*$|^\s*0\s*$", re.I),
    "multiplicity": re.compile(r"singlet|doublet|triplet|quartet|quintet|sextet|septet|octet|^\s*\d+\s*$|"
                               r"high[- ]spin|low[- ]spin|S\s?=", re.I),
}


def implausible(field: str, value: str) -> bool:
    """True when `value` does not look like a value of `field` (fields without a pattern always pass)."""
    if field == "functional":
        # A basis-set or ECP name given as the functional ("LANL2DZ", S9 run B4), unless it names a functional.
        from .text_checks import functionals_mentioned
        return bool(PATTERNS["basis"].search(value)) and not functionals_mentioned(value)
    pattern = PATTERNS.get(field)
    return pattern is not None and not pattern.search(value)
