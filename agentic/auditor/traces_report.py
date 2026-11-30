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
| 3 | 6: extract_card, audit_protocol, 4 x search_protocols | 7 | 13: each call that ran is a pair (outer `search_protocols` under `tools`, inner span of the MCP call); one more outer `search_protocols` with no inner span |
| 4 | 5: extract_card, audit_protocol, search_protocols, 2 x run_check | 5 | the last trace holds the 2nd run_check only |

- **Why Langfuse shows pairs.** No callback fires twice. The outer span is LangChain's `on_tool_start` for our tool (Langfuse `CallbackHandler`); the inner span is the OpenTelemetry span the FastMCP client opens for each MCP `call_tool` (`fastmcp/client/telemetry.py`), which Langfuse also exports because its SDK is built on OpenTelemetry. One tool call that reaches the MCP server = two spans.
- **Request 3, search budget reached.** The agent asked for a 5th search; the policy refused it (`REFUSED: search budget used (4 searches)`), so it has an outer span and no MCP span, and it is not in the journal. The 4-search budget held; the agent did try to go past it.
- **Request 4, two real check calls.** Both were approved by the scripted reviewer and both were refused by validation: first `ωB97X-D` (the whitelist spells it `wB97X-D`, with a Latin w), then `B97-D` (not on the whitelist). Not a double count.
- **Request 4, trace split by the approvals.** Each pause for approval ends one `app.invoke()`; the resume is a new Langfuse trace, and only the last trace id is recorded above. Next step: one Langfuse session or trace context per request.

"""

PROBLEMS = """## Problems found in the traces, and the fixes

| # | Seen in | What the trace showed | Fix | Commit |
|---|---|---|---|---|
| 1 | S5 request 1 | the answer cited `【2202.02370#1】`, a passage no search had returned; the citation check only looked for `[..]` | the check matches any `paper_id#n`, whatever the brackets | d73619b |
| 2 | S5 request 4 | asked for a cited fix and an approved check, the agent used the rules' hints and wrote "if you approve, I will run..." instead of calling `run_check`; 3 prompt changes failed | the verify node sends the agent back when a requested tool was never called, and the `run_check` description says that calling it is how approval is asked | d73619b |
| 3 | S9 traces | with `metal="Ir"` the only Ir paper was the audited report, so every search came back empty and the agent spent its 4 searches rewriting (wasted steps) | the tool relaxes the metal filter itself and says so | d73619b |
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
          f"same run in Langfuse. Tool calls are counted from the run's journal, one line per call that ran; "
          f"see 'Counting tool calls' below for how this compares with Langfuse. "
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
        # Tool calls from the journal: one line per call that ran. Langfuse shows each call that reaches the
        # MCP server as two spans (LangChain tool + FastMCP's OpenTelemetry span), and a call refused by the
        # policy (e.g. the search budget) as one span with no MCP child; neither is a call that ran.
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
