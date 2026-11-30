"""Re-score saved runs with the current checks, keeping the original scores next to the new ones.

    uv run python -m agentic.auditor.eval.rescore agentic/results/eval_runs_v1_before_fixes.jsonl

Why: two checks had a bug found during the first evaluation (the citation pattern did
not see passage ids of uploaded reports). The runs are not repeated: their answers and
memories are saved, so only the measurement changes. Each row keeps `score` (as measured
at run time) and gains `score_rescored` (current checks.py). Writes <file>_rescored.jsonl.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .cases import CASES
from .checks import score

BY_ID = {c.id: c for c in CASES}


def rescore(path: Path) -> Path:
    """Write the rescored copy of a runs file and return its path."""
    out = path.with_name(path.stem + "_rescored.jsonl")
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    with out.open("w", encoding="utf-8") as fh:
        for r in rows:
            res = {"answer": r["answer"], "memory": r["memory"], "approvals": r.get("approvals", []),
                   "seconds": r["seconds"]}
            r["score_rescored"] = score(BY_ID[r["case"]], res)
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    changed = [(r["case"], r["rep"]) for r in rows if r["score"]["pass"] != r["score_rescored"]["pass"]]
    print(f"{len(rows)} runs; pass at run time {sum(r['score']['pass'] for r in rows)}, "
          f"rescored {sum(r['score_rescored']['pass'] for r in rows)}; changed: {changed}")
    return out


if __name__ == "__main__":
    rescore(Path(sys.argv[1]))
