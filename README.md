# ReproChem

> Extracts the seven settings of a geometry optimisation in computational
> chemistry (functional, basis set, dispersion, solvation, charge,
> multiplicity, software), with a source citation for each reported value.
> A small distilled model can run the extraction locally.

## What's new in S6–S7

- **One LangGraph agent.** It extracts cited method cards, audits reporting
  across papers, and revisits the source after a compilation failure. The
  calculation tool allows up to three attempts per paper. See the
  [agent sheet](agentic/S6_multi_agent/agent_sheet.md) and the
  [LangGraph setup](agentic/S5_langgraph/README.md).
- **Deterministic PySCF validation.** The compiler checks cited settings and
  refuses unsupported combinations such as SMD. The generated script reports
  SCF and geometry convergence separately and evaluates the energy at the
  final geometry.
- **Opt-in Langfuse tracing.** The five course scenarios were run and checked
  in Langfuse Cloud. `TRACES.md` records the model and tool calls, tokens,
  duration and outcome for each request. Traces use summaries and omit raw
  document contents and prompts. See the [setup and results](TRACES.md).

The batch audit used three of the twenty requested papers. The conformer
scenario extracted settings but could not run CREST. The energy discrepancy
scenario listed settings to check and identified missing evidence. These
runs establish how the agent behaves on those requests. Scientific
reproduction against published reference energies is still open.

## 1 · User and problem

- **User.** A computational chemistry team that piles up reports,
  spreadsheets, notebooks and papers, and has to find, compare or audit the
  settings of its calculations.
- **Today.** Someone rereads everything by hand, or the documents go to a
  large model through an API. That works, but the documents are confidential
  and every call costs money.
- **Goal.** A local model can return a cited method card offline, with no
  per-document API cost. The card uses `NOT_FOUND` when the extractor cannot
  establish a value. The benchmark below measures both missed values and
  invented values.

## 2 · What the system does

```
document ─► sections ≤ 200 words ─► BM25, 3 passages per field ─► local student ─► cited card
                                                               (Qwen3-1.7B + LoRA)     │
                                                                    PySCF compilation ◄┘
```

- **Input.** A paper (markdown or plain text). DOCX reports, XLSX and CSV
  spreadsheets, and IPYNB notebooks go through `app/ingest.py`.
- **Output.** A method card with a value and its source sentence, or
  `NOT_FOUND`, for each field. Given a molecule as SMILES and a supported
  protocol, the compiler produces a schema-validated specification and a
  PySCF script. RDKit generates the starting geometry. Running the script
  requires a PySCF installation.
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
- **Why these models.** The teacher provides labels for distillation, and the
  student fits on a laptop. The local extraction demo can run offline. The
  recorded LangGraph runs use Groq and export summaries to Langfuse Cloud.

## 2 bis · Voice module: ReproChem Lens

You ask out loud ("explain the BP86 basis set to me in a video"); the system
answers with an animated diagram and, on request, a narrated video in five
acts. Ten verified concepts cover the seven fields of the card; a false
premise is corrected before the explanation starts. `bash scripts/lens.sh`.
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
61% of the base → teacher gap. Figures: `docs/figures.md`.

The [benchmark results](docs/results.md) are generated by
`scripts/results_md.py` and include field-level accuracy and retrieval
recall. See also the [evaluation report](docs/evaluation_report.md), the
[system card](docs/system_card.md) and the [red-team log](docs/red_team_log.md).

## 6 · AI tools used

| Tool | Used for |
|---|---|
| Claude (Cowork) | teacher for the distillation (840 labels); writing and reviewing the code, scripts and documentation; help preparing the second pass of the gold set |
| Qwen3-1.7B | student, the production model |

Every team member must be able to explain any line of this repository,
including the lines an assistant wrote.

## 7 · Team

| Member | Main role | Also worked on |
|---|---|---|
| | ingestion and gold set | |
| | teacher and training data | |
| | LoRA and benchmark | |
| Sutharsan Mahadevan | evaluation and safety | architecture |

## 8 · Course deliverables and current limits

| Session | Deliverable |
|---|---|
| S1 | [Five requests and workflow or agent decisions](agentic/S1_workflow_or_agent/agent_sheet_requests.md) |
| S2 | [Pydantic schemas for the three core tools](app/tool_schemas.py) |
| S3 | [MCP server](server.py) and [client notebook](agentic/S3_mcp_server/reprochem_mcp.ipynb) |
| S4 | [Reflection strategy and memory](agentic/S4_strategy_memory/README.md) |
| S5 | [LangGraph agent and run instructions](agentic/S5_langgraph/README.md) |
| S6 | [Completed agent sheet and single-agent decision](agentic/S6_multi_agent/agent_sheet.md) |
| S6–S7 | [Five Langfuse traces and the bug fixed during replay](TRACES.md) |

The S4 CLI requests approval before calculation. In LangGraph, the model
uses the user's request to decide when to invoke the calculation tool. An
explicit approval step in LangGraph and an independent verifier for the
evidence, execution, convergence and reference comparison are still open.

## Architecture and decisions

How the modules fit together: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Every design choice with the measurement behind it: [docs/DECISIONS.md](docs/DECISIONS.md).

## Safeguards

Every protection is marked in the code with a `SAFEGUARD Sx` comment; the full list, with the attack that tests each one, is in [docs/SAFEGUARDS.md](docs/SAFEGUARDS.md).
