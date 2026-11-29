# S6–S7 · Langfuse tracing

Each LangGraph request has an agent root with a stable name. Model generations, retrieval, embeddings, tool calls, and checks use distinct observation types. MCP transport is nested under the calling tool, with the MCP server's model calls and retrieval nested underneath. The root duration is wall-clock time. Agent tool calls and their nested MCP calls are counted separately. The table counts generations and their tokens. Embeddings in dense retrieval report provider input-token counts when available. JSON metrics report `null` if a generation lacks token counts.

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

The JSON includes each trace URL when export is enabled. The trace input contains the scenario number, and outputs summarize outcomes and counts. Individual steps report details such as the field searched, passage count, selected tools, or calculation status. Raw requests, model reasoning and responses, document contents and identifiers, tool arguments, and raw exceptions stay out of Langfuse.

## Web application and MCP server

Set `REPROCHEM_LANGFUSE=1` in the local `.env` to trace document analysis from the web app and Streamlit, and calls to the standalone MCP server. Install the `tracing` extra for these entry points. `LANGFUSE_TRACING_ENVIRONMENT` defaults to `development`. Filter by the `agent`, `document-analysis`, or `mcp` tag to distinguish the entry points. Telemetry is disabled by default for these services.

ReproChem uses the Langfuse SDK on a dedicated OpenTelemetry provider and builds explicit input and output summaries because framework integrations capture raw prompts, arguments, and responses by default. [Langfuse tracing best practices](https://langfuse.com/docs/observability/best-practices)

## Five-request measurements

These measurements come from live Groq runs with `openai/gpt-oss-120b` as the agent and `qwen/qwen3.8-27b` as the extraction model. Request 3 uses the S5 three-paper demo. Times include provider latency and may vary between runs.

| # | Request | Model calls | Agent tool calls | MCP calls | Total tokens | Seconds | Outcome |
|---|---|---:|---:|---:|---:|---:|---|
| [1](https://cloud.langfuse.com/project/cmx2cim3a0127ad0d5x2nzo9z/traces/032bd5a7f194266a06fb707cee1d52c6) | Extract the seven fields | 9 | 1 | 1 | 12,233 | 48.44 | JSON method settings |
| [2](https://cloud.langfuse.com/project/cmx2cim3a0127ad0d5x2nzo9z/traces/258256d0603bd7fa4a504f8d007c0808) | Prepare a job for a supplied protocol | 15 | 7 | 2 | 16,766 | 7.87 | Explicit refusal for SMD |
| [3](https://cloud.langfuse.com/project/cmx2cim3a0127ad0d5x2nzo9z/traces/8b1c03aa8a1d19c75c344cceb7da5dbe) | Check reporting across three papers | 25 | 3 | 3 | 35,193 | 237.85 | Completeness summary |
| [4](https://cloud.langfuse.com/project/cmx2cim3a0127ad0d5x2nzo9z/traces/49bce2030deeca4ddc51660e0f3fa978) | Reproduce a conformer ensemble | 13 | 5 | 2 | 28,780 | 158.24 | Extracted relevant settings and reported the CREST limitation |
| [5](https://cloud.langfuse.com/project/cmx2cim3a0127ad0d5x2nzo9z/traces/8894f5c61b9e03260657f7c9cbfc7480) | Investigate a relative-energy discrepancy | 9 | 1 | 1 | 13,736 | 35.84 | Settings to check and missing evidence |

The five Cloud traces were read back with the official Langfuse CLI and checked against the local model and tool counts, tokens, and durations. The links require access to the team's project. Additional synthetic runs verified the Web endpoint, standalone MCP tools, embedding observations, and error redaction in Langfuse.

## Failure found in request 2

The baseline used one model call to compile a protocol specifying SMD. It produced a PySCF job with water as the solvent, and the final answer said the calculation had been submitted. The old renderer would have interpreted the solvent as C-PCM, a different model. The Windows run also lacked PySCF, so nothing was submitted. [PySCF PCM implementation](https://pyscf.org/_modules/pyscf/solvent/pcm.html)

The compiler now maps supported settings deterministically, checks each cited setting against its source, and returns a reason for unsupported settings. The generated PySCF script uses the final geometry for the reported energy, with separate SCF and geometry convergence fields. A regression test verifies that SMD is refused and compilation uses zero model calls.

The first replay spent three failed tool calls trying to cite `SMD(water)` when the source said `SMD solvation in water`. Corrections now recover the exact source wording when the cited sentence explicitly contains the same model and solvent. The targeted replay accepted the first solvation correction, repeated no solvation correction, and still refused the unsupported job. Against the first replay, model calls dropped from 18 to 15, agent tool calls from 10 to 7, and tokens from 23,576 to 16,826.
