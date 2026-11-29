# S6–S7 · Langfuse tracing

Each run creates a trace for each of the five numbered S5 requests. The root duration is wall-clock time. Model calls include both the LangGraph model and the extraction model called inside MCP. Tool counts cover the tools exposed to LangGraph. MCP calls are shown separately because they are nested inside those tools. Tokens are the provider's input and output counts, including reasoning tokens where the provider includes them. JSON metrics report `null` when any model call has no usage data.

## Run the five requests

Create a Langfuse project and put `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, and your region's `LANGFUSE_BASE_URL` in the local `.env`. The example uses the EU Cloud endpoint. See the [Langfuse quickstart](https://langfuse.com/docs/observability/get-started).

The five-request runner uses the papers in `data/papers/md` and `GROQ_API_KEY`.

```bash
uv sync --locked --extra agents --extra tracing
REPROCHEM_BASE_URL=https://api.groq.com/openai/v1 \
REPROCHEM_MODEL=qwen/qwen3.8-27b \
REPROCHEM_API_KEY_ENV=GROQ_API_KEY \
uv run python agentic/S5_langgraph/run_requests.py --langfuse \
  --metrics-out /tmp/reprochem-metrics.json --runs-out /tmp/reprochem-runs.md
```

The JSON includes each trace URL when export is enabled. Open the five traces to inspect tool and model calls, token counts, and elapsed time. Request text, paper excerpts, tool arguments, and raw provider errors are kept out of the export. The SDK export was tested against a local OTLP receiver, including parent span IDs and token counts. Cloud trace URLs require project credentials.

## Five-request measurements

These measurements come from live Groq runs with `openai/gpt-oss-120b` as the agent and `qwen/qwen3.8-27b` as the extraction model. Request 2 was replayed separately after the final correction. Request 3 uses the S5 three-paper demo. Times include provider latency and may vary between runs.

| # | Request | Model calls | Agent tool calls | MCP calls | Total tokens | Seconds | Outcome |
|---|---|---:|---:|---:|---:|---:|---|
| 1 | Extract the seven fields | 9 | 1 | 1 | 11,209 | 22.34 | JSON method settings |
| 2 | Prepare a job for a supplied protocol | 15 | 7 | 2 | 16,826 | 28.03 | Explicit refusal for SMD |
| 3 | Check reporting across three papers | 25 | 3 | 3 | 35,339 | 247.03 | Completeness summary |
| 4 | Reproduce a conformer ensemble | 14 | 6 | 2 | 32,742 | 167.55 | Extracted relevant settings, reported that CREST execution is unavailable |
| 5 | Investigate a relative-energy discrepancy | 9 | 1 | 1 | 13,780 | 44.54 | Settings to check and missing evidence |

The table was recorded locally. Inspection of the five runs in the team's Langfuse dashboard awaits the project's credentials.

## Failure found in request 2

The baseline used one model call to compile a protocol specifying SMD. It produced a PySCF job with water as the solvent, and the final answer said the calculation had been submitted. The old renderer would have interpreted the solvent as C-PCM, a different model. The Windows run also lacked PySCF, so nothing was submitted. [PySCF PCM implementation](https://pyscf.org/_modules/pyscf/solvent/pcm.html)

The compiler now maps supported settings deterministically, checks each cited setting against its source, and returns a reason for unsupported settings. The generated PySCF script uses the final geometry for the reported energy, with separate SCF and geometry convergence fields. A regression test verifies that SMD is refused and compilation uses zero model calls.

The first replay spent three failed tool calls trying to cite `SMD(water)` when the source said `SMD solvation in water`. Corrections now recover the exact source wording when the cited sentence explicitly contains the same model and solvent. The targeted replay accepted the first solvation correction, repeated no solvation correction, and still refused the unsupported job. Against the first replay, model calls dropped from 18 to 15, agent tool calls from 10 to 7, and tokens from 23,576 to 16,826.
