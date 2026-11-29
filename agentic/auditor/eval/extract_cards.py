"""Extract the protocol card of the evaluation documents with the local student.

    uv run python agentic/auditor/eval/extract_cards.py            # the papers of PAPERS
    uv run python agentic/auditor/eval/extract_cards.py 2311.01704 # one paper

Writes agentic/results/cards_student.jsonl: one line per paper, the card and the
seconds it took. These are measurement outputs on public papers; the agent itself
keeps no card between requests (S4 memory design).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from agentic.auditor.extraction import extract_card  # noqa: E402
from agentic.auditor.settings import RESULTS, ROOT  # noqa: E402

# 10 metal-centred papers, 2 periodic surfaces, 2 borderline, 6 without metal.
METAL = ["2305.07227", "2311.01704", "2111.04169", "2510.09532", "2201.06514",
         "2504.05542", "2208.13570", "2609.21678", "2207.04987", "2609.38518"]
SURFACE = ["2604.26428", "2610.02905"]
BORDERLINE = ["2609.17385", "2610.02592"]
NO_METAL = ["2202.02370", "2110.03421", "2406.02341", "2505.09606", "1512.08572", "2102.13579"]
PAPERS = METAL + SURFACE + BORDERLINE + NO_METAL
OUT = RESULTS / "cards_student.jsonl"


def done_ids() -> set[str]:
    """Papers already in the output file, so a stopped run can resume."""
    if not OUT.exists():
        return set()
    return {json.loads(line)["paper_id"] for line in OUT.read_text().splitlines() if line.strip()}


def main(ids: list[str]) -> None:
    """Extract every paper of `ids` that is not in the output file yet."""
    OUT.parent.mkdir(parents=True, exist_ok=True)
    skip = done_ids()
    for pid in ids:
        if pid in skip:
            continue
        md = (ROOT / "data/papers/md" / f"{pid}.md").read_text(encoding="utf-8")
        card, seconds = extract_card(md, pid)
        with OUT.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"paper_id": pid, "seconds": seconds,
                                 "card": card.model_dump()}, ensure_ascii=False) + "\n")
        print(pid, seconds, "s", "missing:", card.missing(), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:] or PAPERS)
