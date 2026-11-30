# ReproChem Auditor · S6-S7: traces of the 5 requests

Traced with Langfuse (LangChain callback, `agentic/auditor/langfuse_tracing.py`) and the local trace (`tracing.py`) on 2026-11-30T00:30:15+00:00. Model openai/gpt-oss-120b through OpenRouter, provider pinned to Groq, final code. Numbers from the local trace; the trace id opens the same run in Langfuse. Tool calls come from the run's journal, one line per call that ran; 'Counting tool calls' below compares them with Langfuse. Raw data: `agentic/results/traces_runs.json`.

| Request | Model calls | Tool calls | Total tokens | Total time (s) | Langfuse trace |
|---|---|---|---|---|---|
| 1 | 3 | 2 (extract_card, audit_protocol) | 6417 | 19.2 | `b82388b372743731277efa0df4bf29d1` |
| 2 | 3 | 2 (extract_card, audit_protocol) | 4785 | 28.4 | `d04f28c24bb5b90d787579fb088dea38` |
| 3 | 8 | 6 (extract_card, audit_protocol, search_protocols, search_protocols, search_protocols, search_protocols) | 21647 | 31.7 | `ef807932fd2906f58118f473f49f7455` |
| 4 | 8 | 5 (extract_card, audit_protocol, search_protocols, run_check, run_check) | 23150 | 32.4 | `c3b12c574cbe2b043eb29b94f97c4f8c` |
| 5 | 6 | 4 (extract_card, audit_protocol, search_protocols, search_protocols) | 13007 | 29.9 | `ba93ebb47db6374c0a09fb48dc480946` |

## Counting tool calls: journal, local trace and Langfuse (requests 3 and 4)

| Request | Journal (calls that ran) | Local trace (tool starts) | Langfuse TOOL spans |
|---|---|---|---|
| 3 | 6: extract_card, audit_protocol, 4 x search_protocols | 7 | 13: a pair for each call that ran (outer `search_protocols` under `tools`, inner span of the MCP call), plus one outer `search_protocols` with no inner span |
| 4 | 5: extract_card, audit_protocol, search_protocols, 2 x run_check | 5 | 2: the last trace holds the second run_check only |

- **Why Langfuse shows pairs.** No callback fires twice. The outer span is LangChain's `on_tool_start` for our tool (Langfuse `CallbackHandler`). The inner span is the OpenTelemetry span the FastMCP client opens for each MCP `call_tool` (`fastmcp/client/telemetry.py`); Langfuse exports it too because its SDK is built on OpenTelemetry. A tool call that reaches the MCP server therefore shows as two spans.
- **Request 3 reached the search budget.** The agent asked for a 5th search and the policy refused it (`REFUSED: search budget used (4 searches)`). That attempt has an outer span, no MCP span and no journal line. The budget held.
- **Request 4 made two real check calls.** The scripted reviewer approved both, and validation refused both: first `ωB97X-D` (the whitelist spells it `wB97X-D`, with a Latin w), then `B97-D`, which is not on the whitelist.
- **Requests 3 and 4 went past the token budget.** They used 21,647 and 23,150 tokens against 20,000 (table above). The budget is checked before each model call, so the last call can go past it; `eval/EVAL.md` lists the same limit for the evaluation runs.
- **Request 4's trace is split by the approvals.** Each pause for approval ends one `app.invoke()`, and the resume opens a new Langfuse trace; the table records only the last trace id. Next step: one Langfuse session per request.

## Problems found in the traces, and the fixes

| # | Seen in | What the trace showed | Fix | Commit |
|---|---|---|---|---|
| 1 | S5 request 1 | the answer cited `【2202.02370#1】`, a passage no search had returned; the citation check only looked for `[..]` | the check matches any `paper_id#n`, whatever the brackets | d73619b |
| 2 | S5 request 4 | asked for a cited fix and an approved check, the agent used the rules' hints, wrote "if you approve, I will run..." and never called `run_check`; 3 prompt changes failed | the verify node sends the agent back when a requested tool was never called, and the `run_check` description says that calling it is how approval is asked | d73619b |
| 3 | S9 traces | with `metal="Ir"` the only Ir paper was the audited report, so every search came back empty and the agent spent its 4 searches rewriting | the tool relaxes the metal filter itself and says so | d73619b |
| 4 | S9 traces | each request left its MCP server process running (`ps`: one orphan per run) | one task holds the client, transport with `keep_alive=False` | 2932a7a |
| 5 | S9 runs A2, A4 | the agent skipped `audit_protocol` and named a rule "M1" itself (A2); one reflection round was not enough to get `run_check` called (A4) | "audit" in a request requires the audit tool; rule ids without an audit are flagged; 2 reflection rounds | 7e5c329 |
