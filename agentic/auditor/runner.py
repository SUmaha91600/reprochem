"""Run one request through the Auditor, from the command line or from code.

    uv run python -m agentic.auditor.runner "Audit report 2311.01704: is the metal treated correctly?"
    uv run python -m agentic.auditor.runner --approve "...run a small PySCF check..."

The approver decides on each run_check: on the command line it asks you
(or approves with --approve); the evaluation passes its own policy.
"""
from __future__ import annotations

import argparse
import json
from collections.abc import Callable

from agentic.auditor.session import Session

Approver = Callable[[dict], bool]


def ask_on_terminal(payload: dict) -> bool:
    """Show the requested check and wait for y/n."""
    print("\nApproval needed:", json.dumps(payload))
    return input("Run this PySCF check? [y/N] ").strip().lower() == "y"


def run_request(request: str, approver: Approver = ask_on_terminal, docs: dict[str, str] | None = None,
                internal: set[str] | None = None, models: list[dict] | None = None,
                fallbacks: bool = True, tags: list[str] | None = None) -> dict:
    """Run the Auditor on one request and return its answer, trace and short-term memory.

    fallbacks=False keeps only the primary model: a provider failure then ends the run
    as a failure instead of loading a local model (used by the evaluation).
    """
    s = Session(request, docs=docs, internal=internal, models=models, fallbacks=fallbacks, tags=tags)
    step = s.start()
    while step["status"] == "needs_approval":
        step = s.resume(bool(approver(step["approval"])))
    res = s.result()
    if res["fallback_used"]:
        print(f"WARNING: a fallback model answered ({res['summary']['models_used']}), "
              f"primary was {res['primary_model']}")
    return res


def main() -> None:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("request")
    ap.add_argument("--approve", action="store_true", help="approve every run_check without asking")
    ap.add_argument("--html", help="also write the run's HTML report (graph and steps) to this file")
    args = ap.parse_args()
    approver = (lambda _p: True) if args.approve else ask_on_terminal
    res = run_request(args.request, approver)
    print("\n" + res["answer"])
    print("\n", json.dumps(res["summary"]), f"{res['seconds']} s")
    if args.html:
        from agentic.auditor.inspector.report import from_result, render
        with open(args.html, "w", encoding="utf-8") as fh:
            fh.write(render(from_result(res), page=True))
        print(f"report: {args.html}")


if __name__ == "__main__":
    main()
