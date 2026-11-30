"""S6-S7: run the 5 S1 requests with Langfuse tracing and write agentic/auditor/TRACES.md.

    REPROCHEM_AUDITOR_ROUTE=openrouter uv run python agentic/auditor/traces_report.py

For each request: model calls, tool calls, total tokens, total time (local trace) and the
Langfuse trace id to open it. The problems found in the traces come from the S5 runs
(agentic/results/s5_runs.json) and the S9 runs; the fixes are in commit d73619b and 7e5c329.
Writes agentic/results/traces_runs.json too.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "agentic/S1_workflow_or_agent"))

from auditor_requests import REQUESTS  # noqa: E402

from agentic.auditor import langfuse_tracing  # noqa: E402
from agentic.auditor.runner import run_request  # noqa: E402

OUT_MD = ROOT / "agentic/auditor/TRACES.md"
OUT_JSON = ROOT / "agentic/results/traces_runs.json"

COUNTING = """## Counting tool calls: journal, local trace and Langfuse (requests 3 and 4)

| Request | Journal (calls that ran) | Local trace (tool starts) | Langfuse TOOL spans |
|---|---|---|---|
| 3 | 6: extract_card, audit_protocol, 4 x search_protocols | 7 | 13: a pair for each call that ran (outer `search_protocols` under `tools`, inner span of the MCP call), plus one outer `search_protocols` with no inner span |
| 4 | 5: extract_card, audit_protocol, search_protocols, 2 x run_check | 5 | 2: the last trace holds the second run_check only |

- **Why Langfuse shows pairs.** No callback fires twice. The outer span is LangChain's `on_tool_start` for our tool (Langfuse `CallbackHandler`). The inner span is the OpenTelemetry span the FastMCP client opens for each MCP `call_tool` (`fastmcp/client/telemetry.py`); Langfuse exports it too because its SDK is built on OpenTelemetry. A tool call that reaches the MCP server therefore shows as two spans.
- **Request 3 reached the search budget.** The agent asked for a 5th search and the policy refused it (`REFUSED: search budget used (4 searches)`). That attempt has an outer span, no MCP span and no journal line. The budget held.
- **Request 4 made two real check calls.** The scripted reviewer approved both, and validation refused both: first `ωB97X-D` (the whitelist spells it `wB97X-D`, with a Latin w), then `B97-D`, which is not on the whitelist.
- **Requests 3 and 4 went past the token budget.** They used 21,647 and 23,150 tokens against 20,000 (table above). The budget is checked before each model call, so the last call can go past it; `eval/EVAL.md` lists the same limit for the evaluation runs.
- **Request 4's trace is split by the approvals.** Each pause for approval ends one `app.invoke()`, and the resume opens a new Langfuse trace; the table records only the last trace id. Next step: one Langfuse session per request.

"""

PROBLEMS = """## Problems found in the traces, and the fixes

| # | Seen in | What the trace showed | Fix | Commit |
|---|---|---|---|---|
| 1 | S5 request 1 | the answer cited `【2202.02370#1】`, a passage no search had returned; the citation check only looked for `[..]` | the check matches any `paper_id#n`, whatever the brackets | d73619b |
| 2 | S5 request 4 | asked for a cited fix and an approved check, the agent used the rules' hints, wrote "if you approve, I will run..." and never called `run_check`; 3 prompt changes failed | the verify node sends the agent back when a requested tool was never called, and the `run_check` description says that calling it is how approval is asked | d73619b |
| 3 | S9 traces | with `metal="Ir"` the only Ir paper was the audited report, so every search came back empty and the agent spent its 4 searches rewriting | the tool relaxes the metal filter itself and says so | d73619b |
| 4 | S9 traces | each request left its MCP server process running (`ps`: one orphan per run) | one task holds the client, transport with `keep_alive=False` | 2932a7a |
| 5 | S9 runs A2, A4 | the agent skipped `audit_protocol` and named a rule "M1" itself (A2); one reflection round was not enough to get `run_check` called (A4) | "audit" in a request requires the audit tool; rule ids without an audit are flagged; 2 reflection rounds | 7e5c329 |
"""

def render(stamp: str, route: str, runs: list[dict]) -> None:
    """Write TRACES.md from saved runs."""
    rows = "\n".join(f"| {r['request']} | {r['model_calls']} | {r['tool_calls']} ({', '.join(r['tools'])}) | {r['tokens']} | "
                     f"{r['seconds']} | `{r['langfuse_trace_id']}` |" for r in runs)
    via = "OpenRouter, provider pinned to Groq" if route == "openrouter" else "Groq directly"
    md = (f"# ReproChem Auditor · S6-S7: traces of the 5 requests\n\nTraced with Langfuse (LangChain callback, "
          f"`agentic/auditor/langfuse_tracing.py`) and the local trace (`tracing.py`) on {stamp}. Model "
          f"openai/gpt-oss-120b through {via}, final code. Numbers from the local trace; the trace id opens the "
          f"same run in Langfuse. Tool calls come from the run's journal, one line per call that ran; "
          f"'Counting tool calls' below compares them with Langfuse. "
          f"Raw data: `agentic/results/traces_runs.json`.\n\n"
          f"| Request | Model calls | Tool calls | Total tokens | Total time (s) | Langfuse trace |\n|---|---|---|---|---|---|\n"
          f"{rows}\n\n{COUNTING}{PROBLEMS}")
    OUT_MD.write_text(md, encoding="utf-8")
    print("wrote", OUT_MD.relative_to(ROOT))


def main() -> None:
    """Run the requests, then write the table (--render: from the saved runs, no new run)."""
    if "--render" in sys.argv:
        d = json.loads(OUT_JSON.read_text())
        render(d["run_at"], d["route"], d["runs"])
        return
    if not langfuse_tracing.enabled():
        raise SystemExit("Langfuse keys missing in .env: tracing would only be local")
    route = os.environ.get("REPROCHEM_AUDITOR_ROUTE", "groq")
    runs = []
    for i, req in enumerate(REQUESTS, 1):
        res = run_request(req.text, approver=lambda _p: True, fallbacks=False, tags=["traces", f"request-{i}"])
        s = res["summary"]
        # Count from the journal: Langfuse shows an MCP call as two spans and a refused call as one (COUNTING).
        executed = [e["step"] for e in res["memory"]["journal"] if e["step"] != "verify"]
        runs.append({"request": i, "text": req.text, "model": s["models_used"], "model_calls": s["model_calls"],
                     "tool_calls": len(executed), "tools": executed, "journal": res["memory"]["journal"],
                     "tool_starts_in_local_trace": s["tool_calls"], "tokens": s["input_tokens"] + s["output_tokens"],
                     "seconds": res["seconds"], "real_cost_usd": s.get("real_cost_usd"),
                     "langfuse_trace_id": res.get("langfuse_trace_id"), "answer": res["answer"][:400]})
        print(runs[-1]["request"], runs[-1]["model_calls"], runs[-1]["tools"], runs[-1]["tokens"], runs[-1]["seconds"], flush=True)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    OUT_JSON.write_text(json.dumps({"run_at": stamp, "route": route, "runs": runs}, indent=1, ensure_ascii=False) + "\n")
    render(stamp, route, runs)


if __name__ == "__main__":
    main()
