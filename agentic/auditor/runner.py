"""Run one request through the Auditor, from the command line or from code.

    uv run python -m agentic.auditor.runner "Audit report 2311.01704: is the metal treated correctly?"
    uv run python -m agentic.auditor.runner --approve "...run a small PySCF check..."

The approver decides on each run_check: on the command line it asks you
(or approves with --approve); the evaluation passes its own policy.
"""
from __future__ import annotations

import argparse
import json
import uuid
from collections.abc import Callable

from langgraph.types import Command

from agentic.auditor import settings
from agentic.auditor.graph import build
from agentic.auditor.mcp_session import MCPSession
from agentic.auditor.memory import Run
from agentic.auditor.tools import make_tools
from agentic.auditor import langfuse_tracing
from agentic.auditor.tracing import LocalTrace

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
    models = models or settings.agent_models()
    if not fallbacks:
        models = models[:1]
    run = Run(request=request, docs=dict(docs or {}), internal=set(internal or ()))
    mcp = MCPSession(allow_write=True)
    trace = LocalTrace()
    callbacks = [trace] + [h for h in [langfuse_tracing.handler()] if h]
    approvals: list[dict] = []
    try:
        app = build(run, make_tools(run, mcp), models)
        cfg = {"configurable": {"thread_id": str(uuid.uuid4())}, "callbacks": callbacks,
               "recursion_limit": 40,
               "metadata": {"langfuse_tags": tags or ["auditor"]}}
        out = app.invoke({"messages": [("user", request)]}, cfg)
        while out.get("__interrupt__"):
            payload = out["__interrupt__"][0].value
            decision = bool(approver(payload))
            approvals.append({"request": payload, "approved": decision})
            out = app.invoke(Command(resume=decision), cfg)
        answer = out["messages"][-1].content or ""
    except Exception as err:                                               # noqa: BLE001
        answer = f"ERROR: {type(err).__name__}: {str(err)[:300]}"
    finally:
        mcp.close()
        langfuse_tracing.flush()
    summary = trace.summary()
    primary = models[0]["name"]
    fallback_used = any(m != primary for m in summary["models_used"])
    if fallback_used:
        print(f"WARNING: a fallback model answered ({summary['models_used']}), primary was {primary}")
    return {"request": request, "answer": answer, "seconds": run.seconds(), "approvals": approvals,
            "primary_model": primary, "fallback_used": fallback_used,
            "trace": trace.events, "summary": summary,
            "memory": {"cards": run.cards, "audits": run.audits, "searches": run.searches,
                       "checks": run.checks, "journal": run.journal.entries,
                       "reflections": run.reflections, "model_calls": run.model_calls, "tokens": run.tokens}}


def main() -> None:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("request")
    ap.add_argument("--approve", action="store_true", help="approve every run_check without asking")
    args = ap.parse_args()
    approver = (lambda _p: True) if args.approve else ask_on_terminal
    res = run_request(args.request, approver)
    print("\n" + res["answer"])
    print("\n", json.dumps(res["summary"]), f"{res['seconds']} s")


if __name__ == "__main__":
    main()
