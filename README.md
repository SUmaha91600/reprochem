# ReproChem

> Extracts the seven settings of a geometry optimisation in computational
> chemistry (functional, basis set, dispersion, solvation, charge,
> multiplicity, software), each with the sentence that proves it, using a
> small local model trained by distillation from a large one.

## 1 · User and problem

- **User.** A computational chemistry team that piles up reports,
  spreadsheets, notebooks and papers, and has to find, compare or audit the
  settings of its calculations.
- **Today.** Someone rereads everything by hand, or the documents go to a
  large model through an API. That works, but the documents are confidential
  and every call costs money.
- **If it works.** A local model, offline and with no per-document cost,
  returns each setting with its citation. A setting missing from the document
  is shown as missing (`NOT_FOUND`) and is never guessed.

## 2 · What the system does

```
document ─► sections ≤ 200 words ─► BM25, 3 passages per field ─► local student ─► cited card
                                                               (Qwen3-1.7B + LoRA)     │
                                                                    PySCF compilation ◄┘
```

- **Input.** A paper (markdown or plain text). DOCX reports, XLSX and CSV
  spreadsheets, and IPYNB notebooks go through `app/ingest.py`.
- **Output.** A method card: for each field, the value and its source
  sentence, or `NOT_FOUND`. When the mandatory fields are present, it also
  yields a schema-validated spec and a PySCF script tested on a toy molecule
  (water).
- **Distillation.**
  1. The teacher, Claude, answers field by field on **exactly** the passages
     the student will see (`scripts/export_teacher_tasks.py`). 120 papers ×
     7 fields = 840 answers, produced in the Claude desktop application
     (Cowork), with no key and no API call. `scripts/teacher_label.py` can
     optionally redo them through an API.
  2. Filtering (`scripts/make_sft.py`): a citation missing from the passages,
     a value missing from its citation, or a paper from the gold set → rejected.
     NOT_FOUND is brought down to 50%; each positive answer is repeated three
     times with different distractor passages. Result: 510 training examples
     and 50 validation examples, drawn from disjoint papers.
  3. The student, Qwen3-1.7B, is trained with LoRA using MLX on the Mac
     (`scripts/mac_train.sh`), with the loss computed on the answer only.
- **Why these models.** The teacher is the strongest one available, and its
  answers set the student's ceiling. The student fits on a laptop: in
  production nothing leaves the machine, and the demo runs without a network.

## 2 bis · Voice module: ReproChem Lens

You ask out loud ("explain the BP86 basis set to me in a video"); the system
answers with an animated diagram and, on request, a narrated video in five
acts. Ten verified concepts cover the seven fields of the card. A false
premise, such as BP86 called a basis set when it is a functional, is corrected
before the explanation starts. `bash scripts/lens.sh`.
Details, demo limits and target version: `docs/LENS.md`.

## 3 · Running it (Apple Silicon Mac)

```bash
uv sync                                    # core, from uv.lock
bash scripts/mac_train.sh                  # student LoRA, 30 to 60 min
bash scripts/mac_bench.sh                  # benchmark on the gold set, 20 to 30 min
bash scripts/web.sh                        # the app: one HTML page (extraction, Lens, attacks)
bash scripts/demo.sh                       # the same extraction as a Streamlit page
uv run python scripts/retrieval_ablation.py # chunk size and retriever, no model
uv run --with matplotlib python scripts/figures.py   # every figure, from the result files
```

The gold set comes from `data/gold_review.xlsx`, validated by hand
(`scripts/gold_from_review.py`). Step-by-step guide, extras, troubleshooting:
`RUN.md`. Without a Mac, the older Ollama path is still available (`RUN.md`,
sections 1 to 9).

**Reproducibility.** `uv.lock` is authoritative. The teacher labels
(`data/teacher/`) and the training set (`data/sft/`) are versioned, so
training can be rerun without paying the teacher again. Fixed seed
(`--seed 0`), greedy decoding (temperature 0).

## 4 · Data

`data/README.md` and `docs/licences.md`. 120 arXiv papers under CC-BY,
CC-BY-SA or CC0 licences (`data/corpus_manifest.csv`). The papers themselves
are not versioned; no internal document was used for this submission.

## 5 · Evaluation

Gold set: 15 papers held out from training, 13 of which were kept after
validation (91 fields). They were pre-annotated by a rule-based extractor
(`scripts/preannotate.py`), then validated by hand in two passes
(`data/gold_review_edited.xlsx`, `data/gold_corrections.xlsx`).

Three rows, all fed the same BM25 passages:

| Row | What it is |
|---|---|
| `teacher` | Claude's labels on the gold set papers |
| `student-base` | Qwen3-1.7B without LoRA: the baseline |
| `student-lora` | Qwen3-1.7B + distilled LoRA: the delivered system |

Results on the 13-paper gold set (95% bootstrap intervals):

| | base | LoRA (delivered) | teacher |
|---|---|---|---|
| correct field | 0.56 [0.46 – 0.67] | **0.71 [0.63 – 0.80]** | 0.81 [0.74 – 0.89] |
| invented value when absent ↓ | 0.26 [0.12 – 0.40] | **0.07 [0.00 – 0.16]** | 0.02 [0.00 – 0.07] |
| seconds per paper | 18.1 | 19.8 | — |

Distillation gains +0.15 [+0.07, +0.25] correct fields (paired) and closes
61% of the base → teacher gap (`docs/figures/metrics.json`).

All tables are in `docs/results.md`, generated by `scripts/results_md.py`
from the reports in `eval/`, and in `eval/benchmark.txt`. Figures:
`docs/figures.md`. Analysis: `docs/evaluation_report.md`. System card:
`docs/system_card.md`. Red team: `docs/red_team_log.md`.

## 6 · AI tools used

Claude (Cowork) was the distillation teacher and helped write the Generative AI
course code; Claude Code wrote most of the Auditor and ran its measurements;
OpenCode wrote one reviewed test for S8 (its `/init` rewrite of AGENTS.md was rejected). What each one did and how we checked it:
[AI_USE.md](AI_USE.md). Every team member can explain any line of this
repository, including the lines an assistant wrote.

## 7 · Team

Mahadevan Sutharsan, Mounsi Anis, Pierre Louis. Roles for both courses: [TEAM.md](TEAM.md)
(generated from `team.yaml`, the one place to change them).

## 8 · The agent: ReproChem Auditor (Agentic AI course)

The Auditor audits the computational protocol of a chemistry report, with extra rules for
metal centres (spin state, effective core potentials, exact exchange). It extracts the card
with the local student, checks it against 8 rules that each cite a verified source, searches
the corpus for what similar systems use, proposes a cited fix, and runs a small PySCF check
only after a person approves it. Agent sheet: [agentic/auditor/AGENT_SHEET.md](agentic/auditor/AGENT_SHEET.md).

```bash
uv sync --extra agents --extra chem --extra train --extra docs --extra convert
# .env (never committed): GROQ_API_KEY=...   optional: OPENROUTER_API_KEY, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, LANGFUSE_HOST
# REPROCHEM_AUDITOR_ROUTE=openrouter: same model through OpenRouter, provider pinned to Groq (final evaluation, demo)
uv run python -m agentic.auditor.runner "Audit report 2311.01704: is the metal treated correctly?"
uv run python -m agentic.auditor.ui.app                    # Gradio, http://127.0.0.1:7860
uv run python server.py --http --allow-write               # MCP server for n8n (127.0.0.1:18766/mcp)
uv run --with pytest pytest agentic/auditor/tests -q       # unit tests, no model, no network
uv run python agentic/auditor/run_requests.py              # S5: the 5 requests
uv run python -m agentic.auditor.eval.run_eval --k 3       # S9: 23 cases x 3 runs (above the free tier's daily tokens)
uv run python -m agentic.auditor.eval.metrics --runs agentic/results/eval_runs_rescored.jsonl --score score_rescored
```

**Results on the final code** (30 Nov). Limits of each number: `agentic/auditor/eval/EVAL.md`.

- **Evaluation** (S9, commit d8e11b3, 23 cases × 3 runs, temperature 0): 63 of 69 runs pass (0.913 [0.82, 0.967]),
  pass^3 0.913, real cost 0.0753 USD for the 69 runs (`agentic/results/eval_summary.json`). The 6 failures are
  cases B4 and B5, where the student misses the setting the rule needs. pass^k was not measured at the S9 lab's
  temperature 0.7 (`config.yaml`, `auditor.model_openrouter`).
- **Trajectory**: tool recall 1.0, tool precision 0.824, 0 forbidden calls; latency p50 29.3 s, p95 56.7 s
  (`agentic/results/tool_metrics.json`). Precision is below 1 because the agent searches again after the verify
  node rejects a citation (37 of the 40 searches the cases do not require).
- **Private reports** (SAFEGUARD S34, commit a490a8e): no Langfuse trace for a private report. Live check: a private
  audit with the Langfuse keys set created 0 Langfuse observations (`agentic/results/langfuse_private_test.json`).
  The 69 evaluated runs used public papers only.
- **n8n** (S7), tested live: the webhook runs `audit_protocol` over MCP and returns an approval link; approved,
  `run_check` converged; refused, 0 MCP calls, and a late approval answers 409 (`agentic/results/n8n_test.json`).
- **OpenCode** (S8): `/init` rewrote `AGENTS.md` and dropped our 8 rules, so it was rejected; the planned test of
  `check.normalise` was accepted after review, 29 tests pass (commit c32408a, `agentic/results/opencode_review.json`).
- **Not done**: an HTTP API (`POST /ask`, S10 lab step 6) and an n8n app action such as e-mailing the approval link
  (S7) (`agentic/auditor/LAUNCH_CHECKLIST.md`, `agentic/auditor/n8n/README.md`).

| Session | Deliverable |
|---|---|
| S1 | `agentic/S1_workflow_or_agent/agent_sheet_auditor.md` |
| S2 | `app/tool_schemas.py` (6 tools, read/write, Pydantic), `agentic/auditor/rules/` |
| S3 | `server.py` (FastMCP, stdio and HTTP), `agentic/auditor/mcp_client_demo.py` |
| S4 | `agentic/auditor/STRATEGY_MEMORY.md` |
| S5 | `agentic/auditor/graph.py`, `agentic/auditor/S5_RUNS.md` |
| S6 | `agentic/auditor/AGENT_SHEET.md` |
| S6-S7 | `agentic/auditor/langfuse_tracing.py`, `agentic/auditor/TRACES.md` |
| S7 | `agentic/auditor/n8n/reprochem_audit_approval.json` |
| S8 | `AGENTS.md`, `opencode.jsonc`, `agentic/auditor/OPENCODE_TASK.md`, `agentic/auditor/tests/test_check.py`, `agentic/results/opencode_review.json` |
| S9 | `agentic/auditor/eval/` (test set, checks, pass^k), `agentic/auditor/SAFETY_PLAN.md` |
| S10 | `agentic/auditor/ui/app.py`, `agentic/auditor/LAUNCH_CHECKLIST.md` |
| S11 | `agentic/auditor/inspector/` (run inspector, HTML run report), `agentic/results/inspector_live_test.json` |

### Run inspector (S11, Mounsi Anis)

A local page to start an audit and follow, step by step, what the Auditor did and on what evidence.
Pick a corpus paper or upload a report: extraction and audit start at once, with no agent model.
Ticking *Find cited fixes*, *Check a fixed protocol* or asking a question then starts the agent.
Each step becomes a node of a graph that grows during the run, and a PySCF check waits for the
reviewer's answer on the page. Clicking a node shows its evidence: the card and its quotes, each
finding with its source, the passages a search returned, the check and its result, the answer. Past
runs stay in a history, and any run downloads as one static HTML report (the same report appears
under the Gradio answer). Details: [agentic/auditor/inspector/README.md](agentic/auditor/inspector/README.md).

```bash
REPROCHEM_AUDITOR_ROUTE=openrouter uv run python -m agentic.auditor.inspector.server   # http://127.0.0.1:8770
```

Its safeguards (full table in [docs/SAFEGUARDS.md](docs/SAFEGUARDS.md)):

- **S35**: a private report's run never reaches the disk; public runs go to `data/inspector/` (not committed).
- **S36**: uploads stop at 10 MB, and only formats that `app/ingest.py` converts are accepted.
- **S37**: the server listens on 127.0.0.1 and serves files from `web/` only.
- **S38**: every text in the run report is escaped, so a `<script>` in a quote or an answer stays inert.

**Live check** (30 Nov, merge commit 13b1773, `agentic/results/inspector_live_test.json`). On 2111.04169 the
graph grew from 1 to 11 nodes in 36.7 s and the run appeared at the top of the history. In Chromium, clicking
the extraction node showed the card and its quotes. Asked for fixes and a check, the agent used its 4 searches
(S29 refused a fifth) and answered without calling `run_check`, so the check was not tested from the inspector.
On the Gradio page, the same night, the pinned water request drew the steps graph and offered the HTML report
after Approve, and after Refuse no check ran.

### Launch everything for the demo

One terminal per line. Each page loads its own copy of the local student on its first extraction, so run
one extraction at a time on a 16 GB Mac and do a first one in each page before the audience arrives.

```bash
uv sync --extra agents --extra chem --extra train --extra docs --extra convert   # convert: PDF uploads (pymupdf4llm)
REPROCHEM_AUDITOR_ROUTE=openrouter uv run python -m agentic.auditor.ui.app              # Gradio, http://127.0.0.1:7860 (port fixed in app.py)
REPROCHEM_AUDITOR_ROUTE=openrouter uv run python -m agentic.auditor.inspector.server    # run inspector, http://127.0.0.1:8770
uv run python server.py --http --allow-write                                            # optional: MCP server for n8n, 127.0.0.1:18766/mcp
bash scripts/lens.sh                                                                    # optional: ReproChem Lens, http://localhost:8765
```

The extraction agent of S2-S6 (Mounsi Anis) is in `agentic/S4_strategy_memory/`,
`agentic/S5_langgraph/` and `agentic/S6_multi_agent/`; the Auditor reuses its MCP server and memory classes.

## Architecture and decisions

How the modules fit together: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Every design choice with the measurement behind it: [docs/DECISIONS.md](docs/DECISIONS.md).

## Safeguards

Every protection is marked in the code with a `SAFEGUARD Sx` comment; the full list, with the attack that tests each one, is in [docs/SAFEGUARDS.md](docs/SAFEGUARDS.md).
