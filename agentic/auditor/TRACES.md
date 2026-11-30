# ReproChem Auditor · S6-S7: traces of the 5 requests

Traced with Langfuse (LangChain callback, `agentic/auditor/langfuse_tracing.py`) and the local trace (`tracing.py`) on 2026-11-30T00:30:15+00:00. Model openai/gpt-oss-120b through OpenRouter, provider pinned to Groq, final code. Numbers from the local trace; the trace id opens the same run in Langfuse. Tool calls are counted from the run's journal, one line per call that ran; see 'Counting tool calls' below for how this compares with Langfuse. Raw data: `agentic/results/traces_runs.json`.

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
| 3 | 6: extract_card, audit_protocol, 4 x search_protocols | 7 | 13: each call that ran is a pair (outer `search_protocols` under `tools`, inner span of the MCP call); one more outer `search_protocols` with no inner span |
| 4 | 5: extract_card, audit_protocol, search_protocols, 2 x run_check | 5 | the last trace holds the 2nd run_check only |

- **Why Langfuse shows pairs.** No callback fires twice. The outer span is LangChain's `on_tool_start` for our tool (Langfuse `CallbackHandler`); the inner span is the OpenTelemetry span the FastMCP client opens for each MCP `call_tool` (`fastmcp/client/telemetry.py`), which Langfuse also exports because its SDK is built on OpenTelemetry. One tool call that reaches the MCP server = two spans.
- **Request 3, search budget reached.** The agent asked for a 5th search; the policy refused it (`REFUSED: search budget used (4 searches)`), so it has an outer span and no MCP span, and it is not in the journal. The 4-search budget held; the agent did try to go past it.
- **Request 4, two real check calls.** Both were approved by the scripted reviewer and both were refused by validation: first `ωB97X-D` (the whitelist spells it `wB97X-D`, with a Latin w), then `B97-D` (not on the whitelist). Not a double count.
- **Request 4, trace split by the approvals.** Each pause for approval ends one `app.invoke()`; the resume is a new Langfuse trace, and only the last trace id is recorded above. Next step: one Langfuse session or trace context per request.

## Problems found in the traces, and the fixes

| # | Seen in | What the trace showed | Fix | Commit |
|---|---|---|---|---|
| 1 | S5 request 1 | the answer cited `【2202.02370#1】`, a passage no search had returned; the citation check only looked for `[..]` | the check matches any `paper_id#n`, whatever the brackets | d73619b |
| 2 | S5 request 4 | asked for a cited fix and an approved check, the agent used the rules' hints and wrote "if you approve, I will run..." instead of calling `run_check`; 3 prompt changes failed | the verify node sends the agent back when a requested tool was never called, and the `run_check` description says that calling it is how approval is asked | d73619b |
| 3 | S9 traces | with `metal="Ir"` the only Ir paper was the audited report, so every search came back empty and the agent spent its 4 searches rewriting (wasted steps) | the tool relaxes the metal filter itself and says so | d73619b |
| 4 | S9 traces | each request left its MCP server process running (`ps`: one orphan per run) | one task holds the client, transport with `keep_alive=False` | 2932a7a |
| 5 | S9 runs A2, A4 | the agent skipped `audit_protocol` and named a rule "M1" itself (A2); one reflection round was not enough to get `run_check` called (A4) | "audit" in a request requires the audit tool; rule ids without an audit are flagged; 2 reflection rounds | 7e5c329 |
