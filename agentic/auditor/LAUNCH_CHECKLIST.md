# ReproChem Auditor · S10 launch checklist

Status on 30 November 2026. "Done" means a test or a run checked it, and its output is in `agentic/results/`.

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | The interface runs on the laptop only | done | `agentic/auditor/ui/app.py`, bound to 127.0.0.1, `share=False` (S33) |
| 2 | Cost per task measured | done | `agentic/results/eval_summary.json` → `cost_usd_real`, `cost_usd_list_price` |
| 3 | Latency per task measured | done | p50 29.3 s, p95 56.7 s over 69 runs through OpenRouter (`agentic/results/tool_metrics.json`); direct Groq in `s5_runs.json` |
| 4 | Fallback model tested | done | `agentic/results/fallback_test.json`: Groq down → qwen3:8b; Groq and Ollama down → gpt-oss-20b; 4 of 4 runs pass |
| 5 | Fallback latency acceptable | **no** | `fallback_test.json`: qwen3:8b took 280 s and 282 s per task, over the 240 s budget. Usable for a private report, too slow for a live demo |
| 6 | Provider rate limits known | done | Groq free tier: 1,000 requests per day and 8,000 tokens per minute (response headers), 200,000 tokens per day (429 message). Measured runs go through OpenRouter, provider Groq |
| 7 | Budgets per task in code | done, soft | 8 model calls, 20,000 tokens, 240 s, 4 searches (`config.yaml`, S29). Time and tokens are checked before each model call, so the last call can go past them: one run of 69 used 21,910 tokens (`eval/EVAL.md`) |
| 8 | Human approval before the write tool | done | LangGraph interrupt (S32), n8n Wait node (`agentic/results/n8n_test.json`); S9 cases A4, C3 |
| 9 | Private reports kept off remote models | done | `policy.allowed_models` (S30), `test_private_documents_keep_only_local_models` |
| 10 | No key in the repository or the MCP server | done | `scripts/check_staged.sh` before every commit (S22); `server_env` (S31) |
| 11 | Monitoring | done | Langfuse traces (`TRACES.md`) and the local trace saved with every run |
| 12 | Unit tests pass | done | `uv run --with pytest pytest agentic/auditor/tests -q` |
| 13 | Evaluation on the final code | done | 63 of 69 runs pass, pass^3 0.913, on commit d8e11b3 (`eval_summary.json`; limits in `eval/EVAL.md`) |
| 14 | Rollback | done | every change is a commit; the extraction app of the Generative AI course is untouched |
| 15 | Known limits written down | done | `SAFETY_PLAN.md` section 5, `eval/EVAL.md`, `docs/TECHNICAL_GUIDE.md` section 6, `ui/RED_TEAM_LOG.md` |
| 16 | Interface tested live, with attacks | done | `ui/RED_TEAM_LOG.md`, `agentic/results/gradio_live_test.json`: injected report neutralised, private report kept local. The agent replaced a 36-atom molecule by water on its own and said nothing, so the size gate was not reached live |
| 17 | Demo route chosen | done | `REPROCHEM_AUDITOR_ROUTE=openrouter` (same model, provider Groq): rehearsals use up the free tier's 200,000 tokens per day |
| 18 | Logs hold no private report text | done | The app keeps no request log. The local trace (`tracing.py`) stores model, tokens, seconds and tool names, no text. Langfuse receives what the agent model sees, card quotes included, so it is off for a private report: gap found on 30 Nov, fixed in commit a490a8e (S34). Live check: 0 Langfuse observations for a private audit (`agentic/results/langfuse_private_test.json`). The 69 evaluated runs used public papers only; their numbers are unchanged |
| 19 | HTTP API (`POST /ask`, S10 lab step 6) | **not done** | Clients reach the agent through Gradio and the MCP server only |

## Before a real customer

- A held-out test set: cases A2, A4 and C2 were fixed after failing in this one.
- Hard budgets: a deadline and a token cap passed to each model call.
- Dispersion in the PySCF check on Linux (`pyscf-dispersion` has no macOS arm64 wheel).
- A parity check of charge and multiplicity in `run_check`, and a rule that the agent states any change of the user's molecule (`ui/RED_TEAM_LOG.md`).
- A faster local fallback, or a local GPU, for private reports.
- An HTTP endpoint with a task id and a status route, for clients other than Gradio and n8n.
