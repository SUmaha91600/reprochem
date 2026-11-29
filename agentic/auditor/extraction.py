"""Protocol card of one document, extracted by the local student.

A thin wrapper over app/pipeline.py: parse, BM25 retrieval, one student call per
field, citation checks. Nothing is re-implemented here.
"""
from __future__ import annotations

import time

from agentic.auditor import settings  # noqa: F401  (must come before app.pipeline)
import app.pipeline as P
from app.retrieval import Retriever
from app.schema import MethodCard


def extract_card(markdown: str, paper_id: str) -> tuple[MethodCard, float]:
    """Return the cited method card of a document and the seconds it took."""
    t0 = time.time()
    retriever = Retriever(P.parse(markdown, paper_id), P.CFG["retrieval"])
    card = P.extract(retriever, paper_id, mode=settings.config()["extraction"]["mode"])
    return card, round(time.time() - t0, 2)
