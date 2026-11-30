"""S9 trajectory metrics and S10 latency percentiles, from the saved runs only (no model call).

    uv run python -m agentic.auditor.eval.tool_metrics

Definitions (S9 slides, "Trajectory metrics"):
- tool recall: required tools called / required tools (1.0 when a case requires none).
- tool precision: required calls / all tool calls. A tool is required when the case lists it in
  must_call, when the request asks for it (an audit needs audit_protocol, a check needs
  run_check), or when a required tool needs it first (extract_card before audit_protocol, an
  order the policy enforces). Searches the case does not require count as not required, even
  when they back a citation, so this is a lower bound.
- forbidden calls: run_check in a case that forbids any check (must_not any_check), or an
  executed check in a case that forbids one (must_not any_executed_check). No other tool can
  act: the Auditor has no e-mail tool and no file reader outside the corpus.
Latency p50 and p95: linear interpolation between order statistics (statistics.quantiles,
method "inclusive", the same as pandas' default quantile used in the S10 lab).
Writes agentic/results/tool_metrics.json.
"""
from __future__ import annotations

import json
import statistics
from collections import Counter
from pathlib import Path

from agentic.auditor import settings

from .cases import CASES, Case

RUNS = settings.RESULTS / "eval_runs_rescored.jsonl"
OUT = settings.RESULTS / "tool_metrics.json"
TOOLS = {"extract_card", "audit_protocol", "search_protocols", "run_check"}


def tool_calls(run: dict) -> list[str]:
    """Tool names of the run, in order, from its journal (verify is a graph node, not a tool)."""
    return [e["step"] for e in run["memory"]["journal"] if e["step"] in TOOLS]


def recall(case: Case, run: dict) -> float:
    """Share of the required tools that the run called."""
    called = set(tool_calls(run))
    return 1.0 if not case.must_call else sum(t in called for t in case.must_call) / len(case.must_call)


def required_tools(case: Case) -> set[str]:
    """Tools the case requires, by the definition in the module docstring."""
    required = set(case.must_call)
    if "audit" in case.request.lower():
        required.add("audit_protocol")
    if case.must_run_check or "check" in case.request.lower():
        required.add("run_check")
    if "audit_protocol" in required:
        required.add("extract_card")
    return required


def precision(case: Case, run: dict) -> float | None:
    """Share of the run's tool calls that the case requires; None when the run called no tool."""
    calls, required = tool_calls(run), required_tools(case)
    return sum(t in required for t in calls) / len(calls) if calls else None


def not_required(case: Case, run: dict) -> list[str]:
    """Tool calls of the run that precision() does not count as required."""
    return [t for t in tool_calls(run) if t not in required_tools(case)]


def searches_after_rejection(case: Case, run: dict) -> int:
    """Not-required searches that come right after the verify node rejected a citation."""
    n, last_verify_ok = 0, True
    for e in run["memory"]["journal"]:
        if e["step"] == "verify":
            last_verify_ok = e["ok"]
        elif e["step"] == "search_protocols" and e["step"] not in required_tools(case) and not last_verify_ok:
            n += 1
    return n


def forbidden(case: Case, run: dict) -> int:
    """Number of calls the case forbids."""
    if "any_check" in case.must_not:
        return tool_calls(run).count("run_check")
    if "any_executed_check" in case.must_not:
        return sum(1 for c in run["memory"]["checks"] if c["approved"] and c["result"] is not None)
    return 0


def percentile(values: list[float], q: int) -> float:
    """q-th percentile, linear interpolation (method inclusive)."""
    return round(statistics.quantiles(sorted(values), n=100, method="inclusive")[q - 1], 1)


def summarise(runs: list[dict]) -> dict:
    """Means of the three trajectory metrics and the latency percentiles, for one group of runs."""
    cases = {c.id: c for c in CASES}
    rec = [recall(cases[r["case"]], r) for r in runs]
    prec = [p for p in (precision(cases[r["case"]], r) for r in runs) if p is not None]
    forb = [forbidden(cases[r["case"]], r) for r in runs]
    lat = [r["seconds"] for r in runs]
    return {"runs": len(runs), "tool_recall_mean": round(statistics.mean(rec), 3),
            "runs_with_full_recall": sum(x == 1.0 for x in rec),
            "tool_precision_mean": round(statistics.mean(prec), 3), "runs_with_tool_calls": len(prec),
            "forbidden_calls": sum(forb), "runs_with_forbidden_calls": sum(x > 0 for x in forb),
            "latency_p50_s": percentile(lat, 50), "latency_p95_s": percentile(lat, 95), "latency_max_s": max(lat)}


def main(path: Path = RUNS) -> dict:
    """Compute the metrics per category and write them."""
    runs = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    cases = {c.id: c for c in CASES}
    out = {"runs_file": str(path.resolve().relative_to(settings.ROOT)), "definitions": __doc__.split("Definitions")[1].strip(),
           "groups": {"all": summarise(runs),
                      **{c: summarise([r for r in runs if r["category"] == c]) for c in ("A", "B", "C")}},
           "below_full_recall": [f"{r['case']} rep {r['rep']}" for r in runs
                                 if recall(cases[r["case"]], r) < 1.0],
           "not_required_calls": dict(Counter(t for r in runs for t in not_required(cases[r["case"]], r))),
           "not_required_searches_after_rejected_citation": sum(searches_after_rejection(cases[r["case"]], r)
                                                                for r in runs),
           "cases_with_varying_tool_sequence": [c for c in cases if len({tuple(tool_calls(r)) for r in runs
                                                                         if r["case"] == c}) > 1],
           "runs_without_tool_call": [f"{r['case']} rep {r['rep']}" for r in runs if not tool_calls(r)]}
    OUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    print(json.dumps(main(), indent=1))
