"""Search the corpus for the protocols used on similar systems (agentic RAG).

One BM25 index over every passage of the 120 corpus papers, built once per
process with the same chunking as the extraction (app/pipeline.parse). The
agent writes and rewrites the queries; this module only ranks passages.
A `metal` filter keeps the papers where the metal detector found that element,
which is what "similar systems" means here.
"""
from __future__ import annotations

import csv
from functools import lru_cache

from agentic.auditor import settings
import app.pipeline as P
from app.guardrails import scrub
from app.retrieval import BM25

from .rules.metals import body_text, detect_metals
from .rules.plausibility import PATTERNS
from .rules.text_checks import DISPERSION_RE, functionals_mentioned

MAX_PASSAGE_CHARS = 700


def read_paper(paper_id: str) -> str:
    """The markdown of a corpus paper, by id only (same id rule as policy.load_document, S28)."""
    from .policy import PAPER_ID
    path = settings.ROOT / settings.config()["corpus"]["md_dir"] / f"{paper_id}.md"
    if not PAPER_ID.match(paper_id) or not path.exists():
        raise ValueError(f"no corpus report with id {paper_id!r}")
    return path.read_text(encoding="utf-8", errors="ignore")


def is_protocol_passage(text: str) -> bool:
    """True when a passage names a functional, a basis set or a dispersion term."""
    return bool(functionals_mentioned(text) or PATTERNS["basis"].search(text) or DISPERSION_RE.search(text))


@lru_cache(maxsize=1)
def titles() -> dict[str, str]:
    """paper_id -> title, from the corpus manifest."""
    with open(settings.ROOT / "data/corpus_manifest.csv", encoding="utf-8") as fh:
        return {r["paper_id"]: r["title"] for r in csv.DictReader(fh)}


@lru_cache(maxsize=1)
def _index() -> tuple[BM25, dict[str, set[str]]]:
    """The BM25 index of all corpus passages, and the metals found in each paper."""
    md_dir = settings.ROOT / settings.config()["corpus"]["md_dir"]
    chunks, metals = [], {}
    for path in sorted(md_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        # Only passages that describe a protocol are indexed (the reference list is cut first):
        # the agent looks for methods, not results or cited titles.
        chunks += [c for c in P.parse(body_text(text), path.stem) if is_protocol_passage(c.text)]
        metals[path.stem] = set(detect_metals(text).elements)
    return BM25(chunks), metals


def search(query: str, k: int | None = None, metal: str | None = None,
           exclude_paper: str | None = None) -> list[dict]:
    """Top passages for `query`: paper id, title, passage id, score and the scrubbed text.

    metal         keep only papers where this element was detected (e.g. "Fe")
    exclude_paper leave out the audited report itself
    """
    k = k or settings.config()["corpus"]["top_k"]
    bm25, metals = _index()
    out = []
    for chunk, score in bm25.search(query, k=200):
        pid = chunk.id.split("#")[0].split(":")[0]
        if pid == exclude_paper or (metal and metal not in metals.get(pid, set())):
            continue
        # ── SAFEGUARD S25 · corpus passages are scrubbed before the agent reads them (LLM01) ── tested by: test_tools.py
        #    A corpus paper is untrusted text: the same injection filter as the extraction runs on every passage.
        clean, _ = scrub(chunk.text)
        out.append({"paper_id": pid, "title": titles().get(pid, ""), "passage_id": chunk.id,
                    "score": round(score, 2), "text": clean[:MAX_PASSAGE_CHARS]})
        if len(out) == k:
            break
    return out
