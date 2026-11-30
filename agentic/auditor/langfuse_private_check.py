"""Live check of SAFEGUARD S34: a private report leaves no trace in Langfuse.

    uv run python agentic/auditor/langfuse_private_check.py

Runs one audit with the report marked private (local models only, every check refused),
waits for Langfuse ingestion, then asks the Langfuse API for every observation started
during the run. A control query on a trace saved in traces_runs.json shows that the same
API call does find traces in this project. Writes agentic/results/langfuse_private_test.json.
Needs the Langfuse keys in .env and Ollama with qwen3:8b; the MLX student loads too.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agentic.auditor import langfuse_tracing, settings  # noqa: E402
from agentic.auditor.runner import run_request  # noqa: E402

PAPER = "2311.01704"
REQUEST = f"Audit the protocol of report {PAPER}: is the metal treated correctly?"
OUT = settings.RESULTS / "langfuse_private_test.json"
INGESTION_WAIT_S = 90


def observations(**query) -> int:
    """Number of Langfuse observations matching the query (first page of 100 is enough here)."""
    from langfuse import get_client
    return len(get_client().api.observations.get_many(limit=100, **query).data)


def main() -> dict:
    """Run the private audit and count what reached Langfuse."""
    if not langfuse_tracing.enabled():
        raise SystemExit("Langfuse keys missing in .env: the check would prove nothing.")
    start = datetime.now(timezone.utc)
    res = run_request(REQUEST, approver=lambda _payload: False, internal={PAPER}, tags=["s34-private-check"])
    end = datetime.now(timezone.utc)
    time.sleep(INGESTION_WAIT_S)
    window = observations(from_start_time=start - timedelta(seconds=5), to_start_time=end + timedelta(seconds=5))
    control_id = json.loads((settings.RESULTS / "traces_runs.json").read_text())["runs"][0]["langfuse_trace_id"]
    out = {"run_at": start.isoformat(timespec="seconds"), "request": REQUEST, "private": res["private"],
           "langfuse_keys_set": True, "models_used": res["summary"]["models_used"], "seconds": res["seconds"],
           "langfuse_trace_id_of_run": res["langfuse_trace_id"],
           "langfuse_observations_during_run": window, "ingestion_wait_s": INGESTION_WAIT_S,
           "control_trace_id": control_id, "control_observations_found": observations(trace_id=control_id),
           "answer": res["answer"][:400]}
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    print(json.dumps(main(), indent=1, ensure_ascii=False))
