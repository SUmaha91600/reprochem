# AI-use declaration

Team: Mahadevan Sutharsan, Mounsi Anis, Pierre Louis · Project: ReproChem and the ReproChem Auditor.

Every member can explain any line of this repository, including the lines an assistant wrote. Nothing an assistant produced was kept until it had been run, tested or checked against its source.

## Assistants used to build the project

| Tool | What it did | How it was checked |
|---|---|---|
| Claude (desktop app, Cowork) | Generative AI course. Teacher of the distillation: 840 field labels on exactly the passages the student sees. A second Claude model labelled the gold-set papers only, to compare two teachers (`scripts/second_teacher.py`, `eval/report_teacher-fable.json`). Help writing the code and documents of that course, and preparing the second pass of the gold set | labels filtered by `scripts/make_sft.py` (quote in the passages, value in the quote); the gold set was validated by hand, and no teacher label was copied into it |
| Claude Code (Claude Opus 5.5) | Agentic AI course. Wrote the code of `agentic/auditor/`, the evaluation harness, the hand-in builder, the documents, the technical guide and the deck scripts. Ran the measurements on our Mac: evaluation, fallback test, live Gradio test, n8n test, Langfuse traces. A verifier sub-agent looked up the sources of the audit rules. Drafted the metal-detector labels with Mahadevan Sutharsan | each rule's DOI resolved on Crossref by the verifier (`agentic/auditor/rules/sources_verified.json`), then checked again by hand by Mahadevan Sutharsan; unit tests (`agentic/auditor/tests`); every number written by a script into `agentic/results/`; every diff read and approved by Mahadevan Sutharsan before commit and push |
| OpenCode (1.19.6, model gpt-oss-120b through OpenRouter) | S8. Configured with `AGENTS.md` and `opencode.jsonc`: reading `.env` and pushing are denied, the ReproChem MCP server is declared over stdio with read tools only. Run on 30 Nov by Mahadevan Sutharsan: `/init` rewrote `AGENTS.md` and dropped our 8 rules, so that change was rejected and the file restored; the planned test file `agentic/auditor/tests/test_check.py` was accepted (commit c32408a). Cost $0.02 by OpenCode's counter | `opencode mcp list`: reprochem connected. Every edit approved by hand, then reviewed against `agentic/auditor/OPENCODE_TASK.md`: only the task file changed, the 5 expected values match the prompt, no test weakened, 29 tests pass. The provider of the OpenCode calls was not checked on their generation ids (`agentic/results/opencode_review.json`) |

## Models inside the product

| Model | Role | Where it runs |
|---|---|---|
| Qwen3-1.7B 4-bit + our LoRA adapter | reads the report and extracts the 7 settings with their quotes | on the laptop (MLX) |
| openai/gpt-oss-120b | the Auditor's agent model: chooses the tools and writes the audit. It sees the card, the findings and public corpus passages, never a whole report | Groq API (free tier); the final evaluation and the demo go through OpenRouter with the provider pinned to Groq |
| qwen3:8b (Ollama) | fallback when Groq fails; the only agent model allowed for a private report | on the laptop |
| openai/gpt-oss-20b (Groq) | second fallback, no download | Groq API |
| Browser speech recognition (Web Speech API) and macOS text-to-speech | ReproChem Lens: spoken questions in, narrated diagrams out | the browser's service (needs a network, so never used on confidential documents) and the Mac; the voice is flagged as synthetic (`docs/LENS.md`) |
| bge-m3, bge-reranker-v2-m3 | compared with BM25 for retrieval and left out of the delivered system | on the laptop (`docs/retrieval_ablation.md`) |

## What we checked or decided ourselves

- The gold set of the extraction: 13 papers, 91 fields, validated by hand in two passes (`data/gold_review_edited.xlsx`, `data/gold_corrections.xlsx`).
- The metal labels: all 120 titles read, and every paper with a metal signal checked in its text (`agentic/auditor/eval/metal_labels.py`).
- The decisions on the evaluation: B5 stays a failure, the time budget is 240 s, the final run goes through OpenRouter, and the cases fixed after failing are reported as optimistic (`agentic/auditor/eval/EVAL.md`).

## What no AI decides

- The audit rules are code, and each cites a source a person can open (`agentic/auditor/rules/sources_verified.json`).
- The PySCF check runs only after a person approves it.
- The scores come from exact matching against the hand-made gold set; no model judges another model.
