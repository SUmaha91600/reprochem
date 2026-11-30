# Run inspector

A local page to start an audit from a report and follow what the Auditor did, step by step, with the evidence behind each step.

```bash
uv sync --extra agents --extra chem
uv run python -m agentic.auditor.inspector.server        # http://127.0.0.1:8770
```

## What it does

1. **New analysis.** Add a report (upload, or a corpus paper from `data/papers/md`). Extraction (local student) and audit (sourced rules) start at once, in the server process, with no prompt and no agent model: every request needs these two steps.
2. **Next steps, optional.** Tick *Find cited fixes* and/or *Check a fixed protocol*, or ask a question. The page composes the request (`jobs.compose`) and starts the Auditor agent (`session.py`), seeded with the card and audit so the student does not read the report twice.
3. **Graph.** Each journal line becomes a node, plus the approvals and the policy refusals at the place they happened. It grows while the agent runs. A PySCF check pauses the run until you approve or refuse it, on the page.
4. **History.** Every run, newest first. The five traced requests of `agentic/results/traces_runs.json` are listed read-only.

Click a node to see its evidence: the card with its quotes, each finding with its source, the passages a search returned (marked *cited* when the answer cites them, *consulted* otherwise), the check's parameters and result, the answer.

## HTML report of a run

`report.py` renders any run as one static HTML file: the graph (SVG, laid out from the run's own steps, so it changes with every run) and the list of steps with their evidence. No script, no external file.

| Where | How |
|---|---|
| Gradio (`agentic/auditor/ui/app.py`) | under the answer, and while a check waits for approval; plus a download (not for a private report) |
| this inspector | *Download report* in a run's header (`/api/runs/<id>/report.html`) |
| command line | `uv run python -m agentic.auditor.runner --html run.html "..."`, or `python -m agentic.auditor.inspector.report --trace 4 -o run4.html` for a traced request |

## What it keeps

| Run | Where |
|---|---|
| public corpus report | `data/inspector/<id>.json` (not committed) |
| private report | server memory only, gone when it stops (SAFEGUARD S35) |
| traced requests | read from `agentic/results/traces_runs.json` |

## Files

| File | Role |
|---|---|
| `server.py` | the page and its JSON API, on 127.0.0.1 |
| `jobs.py` | analysis, follow-up, approvals, upload conversion |
| `store.py` | run records and the history list |
| `timeline.py` | run record → graph nodes and edges |
| `report.py`, `report_svg.py` | the static HTML report and its SVG graph |
| `web/` | the page: plain ES modules, no build step; React and React Flow are bundled in `web/vendor.js` (licences in `web/VENDOR_LICENSES.txt`) |

Tests: `uv run --with pytest pytest agentic/auditor/tests/test_inspector.py -q` (fake extraction, audit and agent; no model, no network).

## Limits

- The extraction needs the local student (MLX, Apple Silicon) and the corpus papers; without them an analysis ends with an error.
- The follow-up calls the agent model of `config.yaml` (Groq by default; the local model for a private report) and uses its quota.
- Recorded traces did not save approvals: they are shown as *approved (inferred)* before each check that ran. Their answers are cut where `traces_runs.json` cut them.
- Sources have no page numbers yet (the pipeline reads markdown), so the evidence is the quote and its passage id, not a crop of the PDF page.
