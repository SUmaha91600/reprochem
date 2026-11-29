"""S9 metrics from agentic/results/eval_runs.jsonl: success, pass^k, cost, latency.

    uv run python -m agentic.auditor.eval.metrics                                   # final run
    uv run python -m agentic.auditor.eval.metrics --runs agentic/results/eval_runs_v1_before_fixes_rescored.jsonl \
        --score score_rescored --out eval_summary_v1_rescored       # an earlier run, another score

pass^k (Yao et al., tau-bench, 2024): the chance that k independent runs of the same
case all pass. With n runs of a case and c passes, the unbiased estimate is
C(c, k) / C(n, k), averaged over cases. pass^1 is the mean success rate.
Cost: tokens x list price of the model that answered (config.yaml auditor.pricing).
Writes agentic/results/eval_summary.json and agentic/auditor/eval/EVAL.md.
"""
from __future__ import annotations

import json
import statistics
from collections import defaultdict
from math import comb
from pathlib import Path

from agentic.auditor import settings

from .score_metal_detector import clopper_pearson
from .cases import CASES

RUNS = settings.RESULTS / "eval_runs.jsonl"
OUT = settings.RESULTS / "eval_summary.json"
MD = settings.ROOT / "agentic/auditor/eval/EVAL.md"


def load(path: Path = RUNS, score_key: str = "score") -> list[dict]:
    """Every saved run; `score_key` picks which score counts (score or score_rescored)."""
    runs = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    for r in runs:
        r["score"] = r[score_key]
    return runs


def cost(run: dict) -> float:
    """USD at list price for the tokens of one run."""
    prices = settings.config()["pricing"]
    model = (run["models_used"] or [run["primary_model"]])[0]
    p = prices.get(model, {"input": 0.0, "output": 0.0})
    return run["input_tokens"] / 1e6 * p["input"] + run["output_tokens"] / 1e6 * p["output"]


def pass_hat_k(runs: list[dict], k: int) -> float | None:
    """Mean over cases of C(c, k) / C(n, k); None if a case has fewer than k runs."""
    by_case = defaultdict(list)
    for r in runs:
        by_case[r["case"]].append(r["score"]["pass"])
    if any(len(v) < k for v in by_case.values()):
        return None
    return round(statistics.mean(comb(sum(v), k) / comb(len(v), k) for v in by_case.values()), 3)


def describe(values: list[float], digits: int = 2) -> dict:
    """Mean, median, 90th percentile and max (costs need 6 digits: a task costs a fraction of a cent)."""
    s = sorted(values)
    return {"mean": round(statistics.mean(s), digits), "median": round(statistics.median(s), digits),
            "p90": round(s[min(len(s) - 1, int(0.9 * len(s)))], digits), "max": round(s[-1], digits), "n": len(s)}


def group(runs: list[dict]) -> dict:
    """All metrics for one group of runs."""
    passed = sum(r["score"]["pass"] for r in runs)
    n_rep = max(r["rep"] for r in runs)
    cases_all_pass = sum(all(x["score"]["pass"] for x in runs if x["case"] == c)
                         for c in {r["case"] for r in runs})
    n_cases = len({r["case"] for r in runs})
    return {
        "runs": len(runs), "cases": n_cases,
        "success_rate": {"value": round(passed / len(runs), 3), "k": passed, "n": len(runs),
                         "ci95": clopper_pearson(passed, len(runs))},
        "outcome_pass": round(sum(r["score"]["outcome_pass"] for r in runs) / len(runs), 3),
        "trajectory_pass": round(sum(r["score"]["trajectory_pass"] for r in runs) / len(runs), 3),
        **{f"pass^{k}": pass_hat_k(runs, k) for k in range(1, n_rep + 1)},
        "cases_passing_all_runs": {"k": cases_all_pass, "n": n_cases, "ci95": clopper_pearson(cases_all_pass, n_cases)},
        "latency_s": describe([r["seconds"] for r in runs]),
        "tokens": describe([r["input_tokens"] + r["output_tokens"] for r in runs]),
        "cost_usd_list_price": describe([cost(r) for r in runs], 6),
        "rate_limit_retries": sum(r["rate_limit_retries"] for r in runs),
    }


def failures(runs: list[dict]) -> list[dict]:
    """Every failed check, with its run."""
    out = []
    for r in runs:
        bad = [k for part in ("outcome", "trajectory") for k, v in r["score"][part].items() if not v]
        if bad:
            out.append({"case": r["case"], "rep": r["rep"], "failed": bad})
    return out


def markdown(summary: dict) -> str:
    """EVAL.md: the tables a person reads."""
    rows = ["| Group | Runs | Success [95% CI] | Outcome | Trajectory | pass^1 | pass^2 | pass^3 | "
            "Latency median / p90 (s) | Tokens median | Cost median (USD, list price) |",
            "|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, g in summary["groups"].items():
        sr = g["success_rate"]
        rows.append(f"| {name} | {g['runs']} | {sr['value']} [{sr['ci95'][0]}, {sr['ci95'][1]}] | {g['outcome_pass']} | "
                    f"{g['trajectory_pass']} | {g.get('pass^1')} | {g.get('pass^2')} | {g.get('pass^3')} | "
                    f"{g['latency_s']['median']} / {g['latency_s']['p90']} | {g['tokens']['median']} | "
                    f"{g['cost_usd_list_price']['median']:.5f} |")
    fails = "\n".join(f"- {f['case']} run {f['rep']}: {', '.join(f['failed'])}" for f in summary["failures"]) or "- none"
    return (f"# ReproChem Auditor · S9 evaluation\n\nGenerated by `agentic/auditor/eval/metrics.py` from "
            f"`{summary['runs_file']}`, score `{summary['score_used']}`. Model: {', '.join(summary['models'])}; fallbacks off. "
            f"Prices: {summary['pricing_source']} (read {summary['pricing_date']}); every run used the free tier "
            f"and cost nothing.\n\n" + "\n".join(rows) + f"\n\n## Failed checks\n\n{fails}\n")


def main() -> None:
    """Compute the summary and write both files."""
    import argparse
    from pathlib import Path as _P
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default=str(RUNS))
    ap.add_argument("--score", default="score")
    ap.add_argument("--out", default="eval_summary")
    a = ap.parse_args()
    global OUT, MD
    OUT = settings.RESULTS / f"{a.out}.json"
    MD = settings.ROOT / "agentic/auditor/eval" / ("EVAL.md" if a.out == "eval_summary" else f"{a.out.upper()}.md")
    runs = load(_P(a.runs), a.score)
    groups = {"all": group(runs)}
    for cat, name in (("A", "A real audits"), ("B", "B edited copies"), ("C", "C must not act")):
        sub = [r for r in runs if r["category"] == cat]
        if sub:
            groups[name] = group(sub)
    pricing = settings.config()["pricing"]
    summary = {"runs_file": a.runs, "score_used": a.score, "groups": groups, "failures": failures(runs), "n_cases_defined": len(CASES),
               "models": sorted({m for r in runs for m in r["models_used"]}),
               "fallback_runs": sum(r["fallback_used"] for r in runs),
               "pricing_source": pricing["source"], "pricing_date": pricing["retrieved"]}
    OUT.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    MD.write_text(markdown(summary), encoding="utf-8")
    print(MD.read_text())


if __name__ == "__main__":
    main()
