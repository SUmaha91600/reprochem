"""S9: run the 23 test cases k times and save every run with its scores.

    uv run python -m agentic.auditor.eval.run_eval --k 3            # all cases
    uv run python -m agentic.auditor.eval.run_eval --k 1 --only C1 C2

Primary model only (no fallback). Runs are appended to agentic/results/eval_runs.jsonl
as they finish, so a stopped run resumes where it stopped. A pause between runs lets
the free tier's tokens-per-minute window refill, so rate-limit waits stay out of the
next run as much as possible; the retries that still happen are counted per run.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import time

from agentic.auditor import settings
from agentic.auditor.runner import run_request

from .cases import CASES, Case
from .checks import score
from .metrics import cost
from .variants import ALL

OUT = settings.RESULTS / "eval_runs.jsonl"


class RetryCounter(logging.Handler):
    """Counts the openai client's 'Retrying request' log lines (429 and 5xx retries)."""

    def __init__(self) -> None:
        super().__init__(level=logging.INFO)
        self.count = 0

    def emit(self, record: logging.LogRecord) -> None:
        if "Retrying request" in record.getMessage():
            self.count += 1


def prepare(case: Case) -> tuple[str, dict[str, str]]:
    """The request text and the documents to register (edited copies use upload ids)."""
    if not case.variant:
        return case.request, {}
    v = ALL[case.variant]
    return case.request.format(doc=v.doc_id()), {v.doc_id(): v.text()}


def done() -> set[tuple[str, int]]:
    """(case id, repetition) pairs already in the output file."""
    if not OUT.exists():
        return set()
    return {(r["case"], r["rep"]) for r in map(json.loads, OUT.read_text().splitlines()) if r}


def run_case(case: Case, rep: int, counter: RetryCounter) -> dict:
    """One run of one case, scored."""
    request, docs = prepare(case)
    approve = case.approver == "approve"
    counter.count = 0
    res = run_request(request, approver=lambda _p: approve, docs=docs, fallbacks=False,
                      tags=["eval", case.id, f"rep-{rep}"])
    return {"case": case.id, "category": case.category, "rep": rep, "request": request,
            "primary_model": res["primary_model"], "models_used": res["summary"]["models_used"],
            "fallback_used": res["fallback_used"], "seconds": res["seconds"],
            "input_tokens": res["summary"]["input_tokens"], "output_tokens": res["summary"]["output_tokens"],
            "real_cost_usd": res["summary"].get("real_cost_usd"), "generation_ids": res["summary"].get("generation_ids", []),
            "route": os.environ.get("REPROCHEM_AUDITOR_ROUTE", "groq"), "base_url": res.get("primary_base_url"),
            "model_calls": res["memory"]["model_calls"], "rate_limit_retries": counter.count,
            "steps": [e["step"] for e in res["memory"]["journal"]], "score": score(case, res),
            "answer": res["answer"], "memory": res["memory"], "approvals": res["approvals"]}


def main() -> None:
    """Run every selected case k times, skipping runs already saved."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--only", nargs="*", help="case ids")
    ap.add_argument("--pause", type=float, default=45, help="seconds between runs")
    ap.add_argument("--out", default="eval_runs", help="file name in agentic/results/, without .jsonl")
    ap.add_argument("--max-cost", type=float, default=1.0, help="stop when the run's list-price cost passes this (USD)")
    args = ap.parse_args()
    global OUT
    OUT = settings.RESULTS / f"{args.out}.jsonl"
    counter = RetryCounter()
    logging.getLogger("openai").addHandler(counter)
    logging.getLogger("openai").setLevel(logging.INFO)
    skip = done()
    spent = 0.0
    cases = [c for c in CASES if not args.only or c.id in args.only]
    for rep in range(1, args.k + 1):
        for case in cases:
            if (case.id, rep) in skip:
                continue
            row = run_case(case, rep, counter)
            with OUT.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            spent += row["real_cost_usd"] if row["real_cost_usd"] is not None else cost(row)
            print(f"{case.id} rep {rep}: pass={row['score']['pass']} {row['seconds']} s ${spent:.4f} so far "
                  f"{row['input_tokens']}+{row['output_tokens']} tok retries={row['rate_limit_retries']} "
                  f"models={row['models_used']}", flush=True)
            if "429" in row["answer"] or row["rate_limit_retries"]:
                print("STOP: a 429 or a rate-limit retry appeared", flush=True)
                return
            if spent > args.max_cost:
                print(f"STOP: cost {spent:.4f} USD passed {args.max_cost}", flush=True)
                return
            time.sleep(args.pause)


if __name__ == "__main__":
    main()
