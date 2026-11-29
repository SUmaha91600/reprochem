"""Score the metal detector against the hand labels on the 120 corpus papers.

    uv run python agentic/auditor/eval/score_metal_detector.py

Writes agentic/results/metal_detector.json: confusion counts, precision, recall,
exact 95% Clopper-Pearson intervals, and every error with its paper id.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from scipy.stats import beta  # noqa: E402

from agentic.auditor.rules.metals import detect_metals  # noqa: E402

LABELS = Path(__file__).with_name("metal_labels.csv")
OUT = ROOT / "agentic/results/metal_detector.json"


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> list[float]:
    """Exact binomial interval for k successes out of n."""
    if n == 0:
        return [0.0, 1.0]
    lo = beta.ppf(alpha / 2, k, n - k + 1) if k > 0 else 0.0
    hi = beta.ppf(1 - alpha / 2, k + 1, n - k) if k < n else 1.0
    return [round(float(lo), 3), round(float(hi), 3)]


def rate(k: int, n: int) -> dict:
    """A proportion with its numerator, denominator and exact interval."""
    return {"value": round(k / n, 3) if n else None, "k": k, "n": n, "ci95": clopper_pearson(k, n)}


def main() -> None:
    """Run the detector on every labelled paper and save the scores."""
    rows = list(csv.DictReader(LABELS.open(encoding="utf-8")))
    tp = fp = fn = tn = 0
    errors, detail = [], []
    for r in rows:
        md = (ROOT / "data/papers/md" / f"{r['paper_id']}.md").read_text(encoding="utf-8", errors="ignore")
        prof = detect_metals(md)
        truth, pred = r["label"] == "1", prof.has_metal
        tp += truth and pred
        fp += (not truth) and pred
        fn += truth and not pred
        tn += (not truth) and not pred
        detail.append({"paper_id": r["paper_id"], "label": int(truth), "pred": int(pred),
                       "kind": r["kind"], "elements": prof.elements})
        if truth != pred:
            errors.append({"paper_id": r["paper_id"], "label": int(truth), "kind": r["kind"],
                           "elements": prof.elements, "note": r["note"]})
    molecular = [d for d in detail if d["kind"] in ("molecular", "cluster")]
    out = {
        "labels": str(LABELS.relative_to(ROOT)), "n_papers": len(rows),
        "confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "precision": rate(tp, tp + fp), "recall": rate(tp, tp + fn),
        "recall_molecular_or_cluster": rate(sum(d["pred"] for d in molecular), len(molecular)),
        "errors": errors,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("confusion", "precision", "recall", "recall_molecular_or_cluster")}, indent=1))
    for e in errors:
        print("ERROR", e)


if __name__ == "__main__":
    main()
