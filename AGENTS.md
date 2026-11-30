# AGENTS.md · how a coding agent works in this repository

Read this before changing anything. It applies to every coding agent (OpenCode, Claude Code, Codex) and to people.

## What this repository is

ReproChem extracts the 7 settings of a computational chemistry calculation from a document, each with its citation, using a local student model (Qwen3-1.7B + LoRA, MLX). The ReproChem Auditor (`agentic/auditor/`) is an agent on top of it: it audits a report's protocol against sourced rules, searches the corpus for similar systems, and runs a small PySCF check after a person approves it.

| Folder | What is there |
|---|---|
| `app/` | the extraction pipeline (`pipeline.py`), schemas, guardrails, the HTML app. Do not rewrite it. |
| `app/tool_schemas.py` | Pydantic schemas of every agent tool |
| `server.py` | the MCP server (FastMCP); write tools only with `--allow-write` |
| `agentic/S1_…` to `agentic/S6_…` | the course deliverables of the extraction agent |
| `agentic/auditor/` | the Auditor: `rules/`, `tools.py`, `graph.py`, `policy.py`, `memory.py`, `eval/`, `ui/` |
| `agentic/results/` | measured results, each written by a script named in its file |
| `docs/` | architecture, decisions, safeguards, evaluation reports |

## Setup and tests

```bash
uv sync --extra agents --extra chem --extra train --extra docs   # uv only, never pip
uv run --with pytest pytest agentic/auditor/tests -q             # unit tests, no model, no network (~10 s)
uv run python scripts/security_eval.py                           # the 20 attacks of the extraction app, no model
uv run python -m agentic.auditor.eval.metrics --runs agentic/results/eval_runs_rescored.jsonl \
    --score score_rescored                                       # recompute EVAL.md from the saved runs, no model
```

The agent runs (`agentic/auditor/run_requests.py`, `python -m agentic.auditor.eval.run_eval`) call Groq and the local student: run them only when asked, they use the free-tier quota.

## Rules

1. **No secrets.** Never open, print or commit `.env`, `groq.txt`, `hugging.txt` or any key. Run `bash scripts/check_staged.sh` before every commit.
2. **No invented numbers.** A number in a document comes from a file in `agentic/results/`, `eval/` or `docs/`, written by a script. Do not edit result files by hand: rerun the script.
3. **No unverified reference.** `agentic/auditor/rules/sources_verified.json` only holds sources whose DOI was resolved on Crossref and whose quote was read. Do not add a rule without one.
4. **Small modules.** One responsibility per file, small functions with docstrings and type hints, no file over about 250 lines.
5. **Mark protections.** A new protection gets a `SAFEGUARD Sx` comment and a line in `docs/SAFEGUARDS.md`.
6. **Do not change** `config.yaml` → `teacher.allow_internal` (stays `false`), the budgets in `auditor.budgets`, or the gold set (`eval/testset.jsonl`, `data/gold_*.xlsx`) without the team's agreement.
7. **Data.** The corpus papers (`data/papers/`) and the edited copies (`data/variants/`) are not committed.
8. **Commits** start with the session (`S9: …`). Never push; a person reviews and pushes.

## Permissions for coding agents

`opencode.jsonc` encodes these rules for OpenCode.

| Action | Rule |
|---|---|
| Read the repository | allowed, except `.env` and key files (denied) |
| Edit code and docs | ask |
| Run the unit tests, `git status`, `git diff`, `git log` | allowed |
| Any other shell command | ask |
| `git push`, `git commit`, `rm -rf` | denied (a person commits and pushes) |
| Web fetch | ask |
| Run the agent or the evaluation (remote model calls) | ask |
