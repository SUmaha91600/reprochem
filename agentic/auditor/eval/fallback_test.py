"""S10: test the fallback models by simulating outages.

    uv run python -m agentic.auditor.eval.fallback_test

Scenario 1, Groq down: the primary's endpoint is a closed local port, so every call
fails and LangChain moves to qwen3:8b (Ollama, local).
Scenario 2, Groq and Ollama down: both point to closed ports; gpt-oss-20b answers.
Each scenario runs cases A2 and C3 of the test set, scored with the same checks.
Run it alone: it loads Ollama next to the MLX student (16 GB Mac).
Writes agentic/results/fallback_test.json.
"""
from __future__ import annotations

import json
import time

from agentic.auditor import settings
from agentic.auditor.runner import run_request

from .cases import CASES
from .checks import score

DOWN = "http://127.0.0.1:9/v1"       # nothing listens on port 9: a connection error at once
OUT = settings.RESULTS / "fallback_test.json"


def scenario(name: str, down: list[int]) -> list[dict]:
    """Run the two cases with the models of index `down` made unreachable."""
    models = settings.agent_models()
    for i in down:
        models[i] = {**models[i], "base_url": DOWN, "max_retries": 0}
    out = []
    for case in [c for c in CASES if c.id in ("A2", "C3")]:
        approve = case.approver == "approve"
        res = run_request(case.request, approver=lambda _p: approve, models=models, fallbacks=True,
                          tags=["fallback-test", name, case.id])
        sc = score(case, res)
        out.append({"scenario": name, "case": case.id, "models_used": res["summary"]["models_used"],
                    "model_errors": res["summary"]["model_errors"], "pass": sc["pass"], "seconds": res["seconds"],
                    "input_tokens": res["summary"]["input_tokens"], "output_tokens": res["summary"]["output_tokens"],
                    "failed_checks": [k for part in ("outcome", "trajectory") for k, v in sc[part].items() if not v],
                    "answer": res["answer"][:600]})
        print(out[-1]["scenario"], case.id, out[-1]["models_used"], "pass" if sc["pass"] else "FAIL",
              res["seconds"], "s", flush=True)
        time.sleep(20)
    return out


def main() -> None:
    """Both scenarios, then a one-line summary for the techniques sheet."""
    runs = scenario("groq-down", [0]) + scenario("groq-and-ollama-down", [0, 1])
    took = {s: sorted({m for r in runs if r["scenario"] == s for m in r["models_used"]}) for s in ("groq-down", "groq-and-ollama-down")}
    ok = sum(r["pass"] for r in runs)
    summary = (f"fallback test: Groq down -> {', '.join(took['groq-down']) or 'none'}; Groq and Ollama down -> "
               f"{', '.join(took['groq-and-ollama-down']) or 'none'}; {ok}/{len(runs)} runs pass")
    OUT.write_text(json.dumps({"summary": summary, "runs": runs}, indent=1, ensure_ascii=False) + "\n")
    print(summary)


if __name__ == "__main__":
    main()
