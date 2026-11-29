"""The references behind the audit rules, loaded from sources_verified.json.

Every DOI in that file was resolved on Crossref (title, authors, journal, year)
and the supporting quote was read in the abstract or the full text. A rule whose
source is not VERIFIED is never loaded: dropping a rule is better than citing a
reference nobody checked.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel

FILE = Path(__file__).with_name("sources_verified.json")


class Source(BaseModel):
    """One checked reference and the sentence of it that supports a rule."""

    doi: str
    citation: str
    quote: str
    quote_from: str


@lru_cache(maxsize=1)
def sources() -> dict[str, Source]:
    """Rule id (e.g. "G3") -> its verified source. Unverified entries are left out."""
    out: dict[str, Source] = {}
    for entry in json.loads(FILE.read_text(encoding="utf-8")):
        # ── SAFEGUARD S23 · a rule cites only a verified source (LLM09) ── tested by: test_rules.py
        #    An entry without status VERIFIED is skipped, so its rule cannot fire with an unchecked reference.
        if entry.get("status") != "VERIFIED":
            continue
        rule_id = entry["rule"].split()[0]
        out[rule_id] = Source(doi=entry["doi"], citation=entry["short_citation"],
                              quote=entry["supporting_quote"], quote_from=entry["quote_from"])
    return out


def source(rule_id: str) -> Source | None:
    """The verified source of one rule, or None if it has none."""
    return sources().get(rule_id)
