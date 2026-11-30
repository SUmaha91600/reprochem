# ReproChem Auditor · Agent sheet (S1 to S6)

The extraction agent built in S2-S6 has its own sheet: `agentic/S6_multi_agent/agent_sheet.md`.
This sheet covers the extension, the Auditor.

## Goal and user

- **User.** Computational chemistry teams in pharma and their contract research organisations. Their reports are private; in the demo, public arXiv papers of the corpus stand in for them.
- **Goal.** Read a report, extract its protocol, check it against sourced rules (with extra rules when a metal centre is present: spin state, effective core potentials, exact exchange), find what similar systems in the corpus use, and propose a cited fix. A small PySCF check runs only after a person approves it.
- **Requests and workflow-or-agent decisions (S1):** `agentic/S1_workflow_or_agent/agent_sheet_auditor.md`. Two requests are workflows, three need the agent loop.

## Tools (S2) and MCP server (S3)

| Tool (agent) | MCP tool (`server.py`) | Access | What it does |
|---|---|---|---|
| `extract_card` | `extract_method_card` | read | 7 settings with quotes, by the local student (Qwen3-1.7B + LoRA, MLX) |
| `audit_protocol` | `audit_protocol` | read | 5 general + 3 metal rules, each with a verified source; metal detector |
| `search_protocols` | `search_protocols` | read | BM25 over the method passages of the 120 corpus papers, optional metal filter |
| `run_check` | `run_check` | **write** | PySCF single point of a protocol on a model system of at most 12 heavy atoms; approval first |

- Parameters and outputs are Pydantic models in `app/tool_schemas.py`.
- MCP server: `server.py` (FastMCP), stdio for the agent, Streamable HTTP (`--http`, 127.0.0.1:18766) for n8n. Write tools exist only with `--allow-write`. No external MCP server is reused: the Auditor must not reach the web with a private report.

## Control strategy and memory (S4)

`agentic/auditor/STRATEGY_MEMORY.md`. In short: ReAct in a LangGraph loop, the tool order enforced in code, one reflection round on citations; budgets of 8 model calls, 20,000 tokens, 240 s and 4 searches per task; short-term memory for one request only, long-term memory of procedural lessons, nothing kept about a report.

## Framework (S5)

LangGraph `StateGraph`: `agent` (gpt-oss-120b with the 4 tools) → `tools` (`ToolNode`) → `agent` … → `verify` (citation check) → end. `run_check` calls `interrupt()`; the run resumes with the reviewer's answer (`Command(resume=...)`). Runs on the 5 requests: `agentic/auditor/S5_RUNS.md`.

| Role | Model | Why |
|---|---|---|
| Agent | Groq `openai/gpt-oss-120b`, temperature 0, reasoning effort low | the course model; native tool calls; free tier |
| Fallback 1 | Ollama `qwen3:8b`, local | provider outage; the only model allowed for private documents |
| Fallback 2 | Groq `openai/gpt-oss-20b` | no download, but the same provider as the primary |
| Extraction | Qwen3-1.7B 4-bit + LoRA (rank 8, scale 20, 16 layers), MLX | the report is read on the laptop |

## One agent or several? (S6)

**Decision: one agent.**

| Question | Answer for the Auditor |
|---|---|
| Independent parts that could run in parallel? | No. The search depends on the findings, the findings on the card, the check on the fix. |
| Different expertise or context? | The expertise that differs is already isolated: reading is the student (a tool), judging is the rules (code with sources), finding similar systems is BM25 (a tool). None of them needs to decide what to do next. |
| Context too large for one agent? | No. The agent sees the card, the findings and at most 4 × 3 passages of 450 characters, never a whole report. A task used 4.2k to 6.2k tokens in S5. |
| Would a second agent add a check the first cannot do? | A critic agent was considered for the fixes. The checks that matter are deterministic and cheaper: the verify node checks every cited passage, the rules carry their sources, PySCF checks the protocol. |
| What would a second agent cost? | The free tier gives 8,000 tokens per minute (Groq response headers); a second agent roughly doubles the tokens per task, so the latency too, and errors pass from one agent to the next. |

**When we would change.** A batch audit of many reports would be a parallel workflow of the same agent, not a team. A separate "calculation" agent becomes useful once the checks are long jobs on a cluster that need their own monitoring.

## Approval, controls and budgets

- Human approval before `run_check` (LangGraph interrupt; in n8n, a "Send and wait for approval" step).
- Policy in code (`policy.py`): documents by corpus id only, audit after extraction, no check without an audit, no second check after a refusal, private documents only on the local model.
- Budgets (`config.yaml` → `auditor.budgets`), cost gate of the PySCF job (`compiler.max_basis_functions`), heavy-atom cap of the model system.
- Every protection is marked `SAFEGUARD` in the code and listed in `docs/SAFEGUARDS.md`.
