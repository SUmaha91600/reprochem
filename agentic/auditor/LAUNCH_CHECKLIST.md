# ReproChem Auditor · S10 launch checklist

Status on 30 November 2026. "Done" means checked by a test or a run whose output is in `agentic/results/`.

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | The interface runs on the laptop only | done | `agentic/auditor/ui/app.py`, bound to 127.0.0.1, `share=False` (S33) |
| 2 | Cost per task measured | done | `agentic/results/eval_summary.json` → `cost_usd_real`, `cost_usd_list_price` |
| 3 | Latency per task measured | done | `eval_summary.json` → `latency_s` (through OpenRouter); direct Groq in `s5_runs.json` |
| 4 | Fallback model tested | done | `agentic/results/fallback_test.json`: Groq down → qwen3:8b; Groq and Ollama down → gpt-oss-20b; 4/4 runs pass |
| 5 | Fallback latency acceptable | **no** | qwen3:8b took 280 s and 282 s per task, above the 240 s budget: usable for a private report, too slow for an interactive demo |
| 6 | Provider rate limits known | done | Groq free tier: 1,000 requests/day, 8,000 tokens/min (response headers), 200,000 tokens/day (429 message); measured runs go through OpenRouter, provider Groq |
| 7 | Budgets per task in code | done | 8 model calls, 20,000 tokens, 240 s, 4 searches (`config.yaml`, S29) |
| 8 | Human approval before the write tool | done | LangGraph interrupt (S32), n8n Wait node; S9 cases A4, C3 |
| 9 | Private reports kept off remote models | done | `policy.allowed_models` (S30), `test_private_documents_keep_only_local_models` |
| 10 | No key in the repository or the MCP server | done | `scripts/check_staged.sh` on every commit (S22); `server_env` (S31) |
| 11 | Monitoring | done | Langfuse traces (`TRACES.md`) and the local trace saved with every run |
| 12 | Unit tests pass | done | `uv run --with pytest pytest agentic/auditor/tests -q` |
| 13 | Evaluation on the final code | see EVAL.md | `agentic/auditor/eval/EVAL.md` |
| 14 | Rollback | done | every change is a commit; the extraction app of the Generative AI course is untouched |
| 16 | Interface tested live, with attacks | done | `agentic/auditor/ui/RED_TEAM_LOG.md`, `agentic/results/gradio_live_test.json`: 4 scenarios; injected report neutralised; private report kept local; the agent replaced a 36-atom molecule by water itself, so the size gate was not reached live |
| 17 | Demo route chosen | done | the demo runs with `REPROCHEM_AUDITOR_ROUTE=openrouter` (same model, provider Groq): the Groq free tier stops at 200,000 tokens per day and rehearsals use it up |
| 15 | Known limits written down | done | `SAFETY_PLAN.md` section 5, `EVAL.md` context section, `docs/TECHNICAL_GUIDE.md` section 6 |

## Before a real customer

- A held-out test set (cases A2, A4, C2 were fixed after failing in this one).
- Dispersion in the PySCF check on Linux (`pyscf-dispersion` has no macOS arm64 wheel).
- A faster local fallback, or a local GPU, for private reports.
