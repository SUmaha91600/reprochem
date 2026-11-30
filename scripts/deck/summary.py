"""agentic/results/summary.json: every number the slides use, with the file it comes from.

    uv run python scripts/deck/summary.py

The deck (build_deck.py) and the charts (charts.py) read only this file, so the
deck can be rebuilt anywhere from it.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "agentic/results/summary.json"


def load(rel: str) -> dict:
    """A JSON result file."""
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def gold_missing(field: str) -> dict:
    """How many gold-set papers do not state a field (eval/testset.jsonl, checked by hand)."""
    rows = [json.loads(line) for line in (ROOT / "eval/testset.jsonl").read_text().splitlines() if line.strip()]
    missing = sum(r["fields"][field] == "NOT_FOUND" for r in rows)
    return {"k": missing, "n": len(rows), "source": "eval/testset.jsonl"}


def main() -> None:
    """Collect the slide numbers."""
    ev = load("agentic/results/eval_summary.json")
    groups = {name: {k: g[k] for k in ("runs", "cases", "success_rate", "pass^1", "pass^3", "latency_s",
                                         "tokens", "cost_usd_list_price", "rate_limit_retries", "outcome_pass",
                                         "trajectory_pass", "cost_usd_real", "cost_usd_real_total") if k in g}
              for name, g in ev["groups"].items()}
    det = load("agentic/results/metal_detector.json")
    labels = (ROOT / "agentic/auditor/eval/metal_labels.csv").read_text().splitlines()[1:]
    molecular = sum(1 for line in labels if line.split(",")[1] == "1" and line.split(",")[2] in ("molecular", "cluster"))
    summary = {
        "problem": {"charge_missing_in_gold": gold_missing("charge"),
                    "multiplicity_missing_in_gold": gold_missing("multiplicity"),
                    "metal_papers_molecular_or_cluster": {"k": molecular, "n": len(labels),
                                                          "source": "agentic/auditor/eval/metal_labels.csv"}},
        "design": {"agent_model": "openai/gpt-oss-120b (Groq)", "fallbacks": ["qwen3:8b (Ollama, local)", "openai/gpt-oss-20b (Groq)"],
                   "extraction": "Qwen3-1.7B 4-bit + LoRA rank 8 (MLX)", "tools": 4, "rules": 8,
                   "budgets": load_budgets(), "source": "config.yaml"},
        "results": {"groups": groups, "models": ev["models"], "fallback_runs": ev["fallback_runs"],
                    "run_commit": ev["run_commit"], "runs_file": ev["runs_file"], "score_used": ev["score_used"],
                    "route": "OpenRouter, provider pinned to Groq (latency includes the OpenRouter hop)",
                    "pricing": {"source": ev["pricing_source"], "date": ev["pricing_date"]},
                    "source": "agentic/results/eval_summary.json"},
        "direct_groq_latency_s5": {"seconds": sorted(r["seconds"] for r in load("agentic/results/s5_runs.json")["results"]),
                                   "source": "agentic/results/s5_runs.json"},
        "fallback": {"summary": load("agentic/results/fallback_test.json")["summary"],
                     "source": "agentic/results/fallback_test.json"},
        "first_run_before_fixes": {k: load(f"agentic/results/eval_summary_v1_{k}.json")["groups"]["all"]["success_rate"]
                                   for k in ("as_measured", "rescored")},
        "detector": {"precision": det["precision"], "recall": det["recall"], "source": "agentic/results/metal_detector.json"},
    }
    OUT.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print("wrote", OUT.relative_to(ROOT))


def load_budgets() -> dict:
    """auditor.budgets of config.yaml."""
    import yaml
    return yaml.safe_load((ROOT / "config.yaml").read_text())["auditor"]["budgets"]


if __name__ == "__main__":
    main()
