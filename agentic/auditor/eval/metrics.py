"""S9 metrics from agentic/results/eval_runs.jsonl: success, pass^k, cost, latency.

    uv run python -m agentic.auditor.eval.metrics --runs agentic/results/eval_runs_rescored.jsonl \
        --score score_rescored                                      # final run, as in EVAL.md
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
RUN_COMMIT = "d8e11b3"   # the commit the final run started from (git log)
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
        **({"cost_usd_real": describe([r["real_cost_usd"] for r in runs], 6),
            "cost_usd_real_total": round(sum(r["real_cost_usd"] for r in runs), 6)}
           if runs and all(r.get("real_cost_usd") is not None for r in runs) else {}),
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
    notes = summary.get("notes", "") + trajectory_section(summary.get("tool_metrics"))
    fails = "\n".join(f"- {f['case']} run {f['rep']}: {', '.join(f['failed'])}" for f in summary["failures"]) or "- none"
    return (f"# ReproChem Auditor · S9 evaluation\n\nGenerated by `agentic/auditor/eval/metrics.py` from "
            f"`{summary['runs_file']}`, score `{summary['score_used']}`. Model: {', '.join(summary['models'])}; fallbacks off. "
            f"List prices: {summary['pricing_source']} (read {summary['pricing_date']}).\n\n" + "\n".join(rows) + f"\n\n{notes}## Failed checks\n\n{fails}\n")


def trajectory_section(tm: dict | None) -> str:
    """Tool recall, tool precision, forbidden calls and latency p50/p95 (tool_metrics.py)."""
    if not tm:
        return ""
    rows = ["| Group | Tool recall | Tool precision | Forbidden calls | Latency p50 / p95 (s) |", "|---|---|---|---|---|"]
    rows += [f"| {k} | {g['tool_recall_mean']} | {g['tool_precision_mean']} | {g['forbidden_calls']} | "
             f"{g['latency_p50_s']} / {g['latency_p95_s']} |" for k, g in tm["groups"].items()]
    nr = tm["not_required_calls"]
    return ("## Trajectory metrics and latency percentiles\n\nFrom `agentic/results/tool_metrics.json` "
            "(`agentic/auditor/eval/tool_metrics.py`, definitions in its docstring). Means over runs.\n\n"
            + "\n".join(rows) + "\n\n"
            f"- Precision is below 1 because of {nr.get('search_protocols', 0)} searches the cases do not require "
            f"and {nr.get('audit_protocol', 0)} audits in A1, which asks for the settings only. "
            f"{tm['not_required_searches_after_rejected_citation']} of these searches come right after the verify "
            "node rejected a citation that no search had returned.\n"
            f"- {', '.join(tm['runs_without_tool_call'])}: no tool call. The agent refuses because \"../../.env\" is not a paper id.\n\n")


def final_notes(runs: list[dict], g: dict) -> str:
    """Context and limits printed next to the final numbers."""
    s5 = json.loads((settings.RESULTS / "s5_runs.json").read_text())["results"]
    s5_lat = sorted(r["seconds"] for r in s5)
    v1 = {k: json.loads((settings.RESULTS / f"eval_summary_v1_{k}.json").read_text())["groups"]["all"]
          for k in ("as_measured", "rescored")}
    route = sorted({r.get("route", "groq") for r in runs})
    real = f"real cost {g['cost_usd_real_total']} USD in total (OpenRouter usage), " if "cost_usd_real_total" in g else ""
    cap = settings.budgets()["max_tokens"]
    over = [f"{r['case']} rep {r['rep']}" for r in runs if r["memory"].get("tokens", 0) >= cap]
    temp = settings.config()["model_openrouter"]["temperature"]
    varying = json.loads((settings.RESULTS / "tool_metrics.json").read_text())["cases_with_varying_tool_sequence"]
    return (
        "## Context and limits of these numbers\n\n"
        f"- Temperature {temp} (config.yaml, auditor.model_openrouter). The S9 lab measures pass^k at 0.7; this "
        "set was not run at 0.7. At temperature 0 the runs still differ: the tool sequence changes between the 3 "
        f"runs of {len(varying)} of the 23 cases ({', '.join(varying)}; tool_metrics.json), and no case's result "
        "changes, so pass^3 equals pass^1. A run at 0.7 would likely show more variation; it was not measured.\n"
        f"- Route: {', '.join(route)}. The final run went through OpenRouter with the provider pinned to Groq "
        "(order [\"Groq\"], allow_fallbacks false), because the Groq free tier stops gpt-oss-120b at 200,000 tokens "
        f"per day. Latency includes the OpenRouter hop: median {g['latency_s']['median']} s, p90 "
        f"{g['latency_s']['p90']} s. Direct Groq latency, measured in S5 on the 5 requests: {s5_lat[0]} to "
        f"{s5_lat[-1]} s (agentic/results/s5_runs.json).\n"
        "- Provider: 12 of 306 generation ids, sampled with seed 0, were all served by Groq "
        "(agentic/results/eval_runs_provider_check.json).\n"
        f"- Cost: {real}median {g['cost_usd_list_price']['median']} USD per task at Groq list price.\n"
        "- Tuned on the test set: cases A2, A4 and C2 failed in the first run of this same set and were fixed "
        "afterwards (commit 7e5c329). Their results here are optimistic; measuring the fixes without that bias needs "
        "a held-out set.\n"
        "- B4 and B5 fail in all 3 runs, and the cause is the student's extraction. In B4 (dispersion removed from a "
        "noble-metal paper) the functional is read as a basis-set name, so G3 cannot run. In B5 (wB97X-D + D3) the D3 "
        "term is not extracted, so G5 cannot fire. This extraction limit is left unfixed on purpose.\n"
        f"- Time budget: {settings.budgets()['max_seconds']} s of wall time per request (config.yaml). The code checks "
        "it before each model call, so a call already running can overrun it (soft enforcement).\n"
        "- A7 rep 1 took 194.7 s, over the 120 s of the first design and within 240 s. One model call took 164.6 s of "
        "it (Langfuse trace 510298e4). OpenRouter's generation records for the run's 6 generation ids (saved in "
        "eval_runs.jsonl) give 1.9 s of generation time at Groq, so the wait was in the OpenRouter hop. No run went "
        "over 240 s. The check within_time_budget was added after the run and applied to the saved runs "
        "(score_rescored); no result changed.\n"
        f"- Token budget: {cap} tokens per request, also checked before each model call, so the last call can go past "
        f"it. {len(over)} of {len(runs)} runs did ({', '.join(over) or 'none'}; maximum {g['tokens']['max']} tokens). "
        "No check of the evaluation measures it.\n"
        "- Next step, not done: a hard deadline capping each model call and each tool by the time left, and a token "
        "cap passed to each call.\n"
        "- Searches are counted when they run (within_search_budget, from the journal). A search refused by the "
        "4-search budget leaves no line in the saved runs. TRACES.md shows one: request 3 asked for a 5th search and "
        "the policy refused it, so the budget was reached and held.\n"
        f"- Code: the run started from commit {RUN_COMMIT} (30 Nov, 00:01). The two files edited while it ran "
        "(session.py, metrics.py) were reverted, and the MCP server each request starts imports neither.\n"
        "- Privacy gap found on 30 Nov, after this run: the Langfuse callback received the card quotes of a private "
        "report. Fixed in commit a490a8e (SAFEGUARD S34, session.py); live check in "
        "agentic/results/langfuse_private_test.json. The 69 runs audited public corpus papers only (run_eval.py marks "
        "no report private), and the fix changes nothing for a public report, so these numbers are unchanged.\n"
        f"- First run, before the fixes (46 runs, k = 2): success {v1['as_measured']['success_rate']['value']} as "
        f"measured, {v1['rescored']['success_rate']['value']} re-scored with the fixed citation check "
        "(eval_summary_v1_as_measured.json, eval_summary_v1_rescored.json).\n\n")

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
    summary = {"runs_file": a.runs, "score_used": a.score, "run_commit": RUN_COMMIT if a.out == "eval_summary" else None,
               "groups": groups, "failures": failures(runs), "n_cases_defined": len(CASES),
               "models": sorted({m for r in runs for m in r["models_used"]}),
               "fallback_runs": sum(r["fallback_used"] for r in runs),
               "pricing_source": pricing["source"], "pricing_date": pricing["retrieved"]}
    if a.out == "eval_summary":
        from . import tool_metrics
        summary["tool_metrics"] = tool_metrics.main(_P(a.runs))
        summary["notes"] = final_notes(runs, groups["all"])
    OUT.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    MD.write_text(markdown(summary), encoding="utf-8")
    print(MD.read_text())


if __name__ == "__main__":
    main()
