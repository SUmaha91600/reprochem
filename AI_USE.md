# AI-use declaration

Team: Mahadevan Sutharsan, Mounsi Anis, Pierre Louis · Project: ReproChem and the ReproChem Auditor.

Every member can explain any line of this repository, including the lines an assistant wrote.
Nothing an assistant produced was kept without being run, tested or checked against its source.

## Tools used to build the project

| Tool | Used for | How we checked it |
|---|---|---|
| Claude (desktop app, Cowork) | Generative AI course: teacher of the distillation (840 field labels on the passages the student sees); help writing the code and documents of that course | labels filtered by `scripts/make_sft.py` (quote in the passages, value in the quote); gold set annotated without the teacher |
| Claude Code (Claude Opus 5.5) | Agentic AI course: code of `agentic/auditor/`, the evaluation harness, the documents and the slides; a verifier sub-agent looked up the sources of the audit rules | every DOI resolved on Crossref by the verifier and again by hand; unit tests (`agentic/auditor/tests`); every number written by a script into `agentic/results/` |
| OpenCode | S8: one test file, reviewed before it was accepted (`agentic/auditor/OPENCODE_TASK.md`) | review checklist in that file |

## Models inside the product

| Model | Role | Where it runs |
|---|---|---|
| Qwen3-1.7B 4-bit + our LoRA adapter | reads the report and extracts the 7 settings with their quotes | on the laptop (MLX) |
| openai/gpt-oss-120b (Groq) | the Auditor's agent model: chooses the tools and writes the audit | Groq API, free tier; sees the card, the findings and public corpus passages, never a whole report |
| qwen3:8b (Ollama) | fallback when Groq fails; the only agent model allowed for a private report | on the laptop |
| openai/gpt-oss-20b (Groq) | second fallback, no download | Groq API |

## What no AI decides

- The audit rules are code, and each cites a source a person can open (`agentic/auditor/rules/sources_verified.json`).
- The PySCF check runs only after a person approves it.
- The gold set of the extraction was validated by hand.
