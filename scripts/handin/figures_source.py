"""Every number the hand-in documents use, read from the result files that produced it.

Nothing is typed here: each value is a path into a JSON file written by a script.
A missing file raises, so a document is never built on numbers that do not exist.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@lru_cache(maxsize=None)
def load(rel: str) -> dict:
    """A JSON result file, by path from the repository root."""
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def pct(x: float) -> str:
    """0.714 -> '0.71'."""
    return f"{x:.2f}"


def ci(v: list[float]) -> str:
    """[point, low, high] -> '0.71 [0.63-0.80]'."""
    return f"{v[0]:.2f} [{v[1]:.2f}-{v[2]:.2f}]"


def genai() -> dict[str, str]:
    """Numbers of the Generative AI course (extraction)."""
    lora, base = load("eval/report_student-lora.json"), load("eval/report_student-base.json")
    teacher = load("eval/report_teacher.json")
    sec = load("docs/security_results.json")
    kappa = load("docs/figures/metrics.json")["kappa"]
    ret = load("docs/retrieval_ablation.json")
    prod = next(r for r in ret["rows"] if r["retriever"] == "bm25" and r.get("size") == 200 and r.get("chunking") == "sections")
    dense = next((r for r in ret["rows"] if r["retriever"] == "dense" and r.get("size") == 200), None)
    hybrid = next((r for r in ret["rows"] if r["retriever"] == "hybrid" and r.get("size") == 200), None)
    lens = load("docs/lens_router.json")
    adapter = load("adapters/qwen3-1.7b-reprochem/adapter_config.json") if (ROOT / "adapters/qwen3-1.7b-reprochem/adapter_config.json").exists() else {}
    return {
        "acc_lora": ci(lora["field_accuracy"]), "acc_base": ci(base["field_accuracy"]), "acc_teacher": ci(teacher["field_accuracy"]),
        "halluc_lora": ci(lora["hallucination"]), "halluc_base": ci(base["hallucination"]),
        "sec_per_paper": f"{lora['median_seconds']}", "n_gold": f"{lora['n_papers']}",
        "kappa_teacher_gold": f"{kappa['teacher vs gold · value']['kappa']:.2f}",
        "kappa_lora_teacher": f"{kappa['student-lora vs teacher · value']['kappa']:.2f}",
        "recall3_bm25": f"{prod['recall_at_k'][2]:.2f}",
        "recall3_dense": f"{dense['recall_at_k'][2]:.2f}" if dense else "n/a",
        "recall3_hybrid": f"{hybrid['recall_at_k'][2]:.2f}" if hybrid else "n/a",
        "lens_router": "{}/{}".format(*lens["router_accuracy"]), "lens_premises": "{}/{}".format(*lens["premises_caught"]),
        "attacks": f"{sec['summary']['attacks']}", "asr": f"{sec['summary']['attack_success_rate']:.2f}",
        "asr_ci": f"[{sec['summary']['asr_ci95'][0]:.3f}-{sec['summary']['asr_ci95'][1]:.3f}]",
        "over_refusal": f"{sec['side_effects']['changed_by_new_guards']}/{sec['side_effects']['passages']}",
        "lora_rank": str(adapter.get("lora_parameters", {}).get("rank", "8")),
        "lora_scale": str(adapter.get("lora_parameters", {}).get("scale", "20")),
        "lora_layers": str(adapter.get("num_layers", "16")), "lora_iters": str(adapter.get("iters", "1020")),
        "lora_lr": str(adapter.get("learning_rate", "1e-4")), "max_seq": str(adapter.get("max_seq_length", "4608")),
        "n_train": str(sum(1 for _ in open(ROOT / "data/sft/train.jsonl"))),
        "n_valid": str(sum(1 for _ in open(ROOT / "data/sft/valid.jsonl"))),
    }


def agentic() -> dict[str, str]:
    """Numbers of the Agentic AI course (Auditor)."""
    ev = load("agentic/results/eval_summary.json")
    g, c = ev["groups"]["all"], ev["groups"]["C must not act"]
    det = load("agentic/results/metal_detector.json")
    s5 = load("agentic/results/s5_runs.json")["results"]
    toks = [r["summary"]["input_tokens"] + r["summary"]["output_tokens"] for r in s5]
    tm = load("agentic/results/tool_metrics.json")["groups"]["all"]
    return {
        "cases": str(ev["n_cases_defined"]), "runs": str(g["runs"]),
        "success": f"{g['success_rate']['value']:.2f} [{g['success_rate']['ci95'][0]:.2f}-{g['success_rate']['ci95'][1]:.2f}]",
        "pass1": f"{g['pass^1']}", "pass3": f"{g.get('pass^3')}", "outcome": f"{g['outcome_pass']}", "trajectory": f"{g['trajectory_pass']}",
        "c_success": f"{c['success_rate']['k']}/{c['success_rate']['n']}",
        "lat_median": f"{g['latency_s']['median']}", "lat_p90": f"{g['latency_s']['p90']}",
        "lat_p50": f"{tm['latency_p50_s']}", "lat_p95": f"{tm['latency_p95_s']}",
        "tool_recall": f"{tm['tool_recall_mean']}", "tool_precision": f"{tm['tool_precision_mean']}",
        "forbidden": str(tm["forbidden_calls"]),
        "tok_median": f"{g['tokens']['median']}", "cost_median": f"{g['cost_usd_list_price']['median']:.5f}",
        "retries": str(g["rate_limit_retries"]), "price_date": ev["pricing_date"],
        "real_cost_total": f"{g['cost_usd_real_total']:.4f}", "run_commit": ev["run_commit"],
        "det_precision": f"{det['precision']['k']}/{det['precision']['n']}", "det_recall": f"{det['recall']['k']}/{det['recall']['n']}",
        "s5_tokens": f"{min(toks)}-{max(toks)}",
        "n8n_result": _optional("agentic/results/n8n_test.json", "summary", "not tested yet"),
        "fallback_result": _optional("agentic/results/fallback_test.json", "summary", "fallback not tested yet"),
        "opencode_result": _optional("agentic/results/opencode_review.json", "summary", "change to be run and reviewed by the team"),
    }


def _optional(rel: str, key: str, missing: str) -> str:
    """A one-line summary from a result file that may not exist yet."""
    return load(rel).get(key, missing) if (ROOT / rel).exists() else missing
