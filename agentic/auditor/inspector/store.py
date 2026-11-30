"""Where the run inspector keeps its runs.

Live runs of public corpus reports are written to data/inspector/ (not committed),
one JSON file per run. Runs of private reports stay in memory and are gone when
the server stops. The five traced requests of agentic/results/traces_runs.json are
listed too, read-only, so the history is not empty on a fresh checkout.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from agentic.auditor import settings

RUNS_DIR = settings.ROOT / "data" / "inspector"
RECORDED = settings.RESULTS / "traces_runs.json"
PAPER_IN_TEXT = r"(\d{4}\.\d{4,5})"


def summary(rec: dict) -> dict:
    """What the history list shows for one run."""
    keys = ("id", "paper_id", "title", "status", "outcome", "created", "seconds", "private", "source", "actions")
    return {k: rec.get(k) for k in keys}


def outcome(rec: dict) -> str:
    """One short label for the history: what the run ended with."""
    status = rec.get("status")
    if status in ("extracting", "auditing", "running"):
        return "Running"
    if status == "needs_approval":
        return "Waiting for approval"
    if status == "error" or (rec.get("answer") or "").startswith("ERROR"):
        return "Failed"
    if status == "ready":
        n = len((rec.get("audit") or {}).get("findings", []))
        return f"{n} finding{'s' * (n != 1)}"
    mem = rec.get("memory") or {}
    journal = rec.get("journal") or mem.get("journal") or []
    checks = [e for e in journal if e["step"] == "run_check" and "refused by the reviewer" not in e["detail"]]
    if checks and not any(e["ok"] for e in checks):
        return "Checks rejected"
    if rec.get("refusals") or mem.get("refusals"):
        return "Stopped by policy"
    return "Answered"


class Store:
    """Thread-safe run records: live ones in memory, public ones also on disk."""

    def __init__(self, runs_dir: Path = RUNS_DIR, recorded: Path | None = RECORDED):
        self.dir = runs_dir
        self.lock = threading.Lock()
        self.runs: dict[str, dict] = {}
        for rec in load_recorded(recorded) + self._load_saved():
            self.runs[rec["id"]] = rec

    def _load_saved(self) -> list[dict]:
        if not self.dir.exists():
            return []
        out = []
        for path in sorted(self.dir.glob("*.json")):
            try:
                rec = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if rec.get("status") in ("extracting", "auditing", "running", "needs_approval"):
                rec["status"], rec["error"] = "error", "the server stopped during this run"
            out.append(rec)
        return out

    def get(self, run_id: str) -> dict | None:
        with self.lock:
            rec = self.runs.get(run_id)
            return json.loads(json.dumps(rec)) if rec else None

    def put(self, rec: dict) -> None:
        """Insert or replace a run; save it unless it is private or recorded."""
        rec["outcome"] = outcome(rec)
        with self.lock:
            self.runs[rec["id"]] = rec
            # ── SAFEGUARD S35 · a private report's run is never written to disk (LLM02) ── tested by: test_inspector.py
            #    The card quotes and findings of a private report live in the server's memory only.
            if rec.get("private") or rec.get("source") == "recorded":
                return
            self.dir.mkdir(parents=True, exist_ok=True)
            (self.dir / f"{rec['id']}.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")

    def update(self, run_id: str, **fields) -> dict:
        """Change some fields of a run and save it."""
        with self.lock:
            rec = dict(self.runs[run_id])
        rec.update(fields)
        self.put(rec)
        return rec

    def history(self) -> list[dict]:
        """Every run, newest first."""
        with self.lock:
            recs = list(self.runs.values())
        return [summary(r) for r in sorted(recs, key=lambda r: r.get("created", 0), reverse=True)]


def manifest_titles() -> dict[str, str]:
    """paper_id -> title, from data/corpus_manifest.csv."""
    import csv
    with open(settings.ROOT / "data/corpus_manifest.csv", encoding="utf-8") as fh:
        return {r["paper_id"]: r["title"] for r in csv.DictReader(fh)}


def load_recorded(path: Path | None) -> list[dict]:
    """The traced requests of S6-S7 as read-only run records."""
    if not path or not path.exists():
        return []
    import re
    data = json.loads(path.read_text(encoding="utf-8"))
    titles = manifest_titles()
    at = time.mktime(time.strptime(data["run_at"][:19], "%Y-%m-%dT%H:%M:%S"))
    out = []
    for r in data["runs"]:
        m = re.search(PAPER_IN_TEXT, r["text"])
        rec = {"id": f"trace-{r['request']}", "source": "recorded", "status": "done", "private": False,
               "paper_id": m.group(1) if m else "", "title": titles.get(m.group(1) if m else "", f"Traced request {r['request']}"),
               "request": r["text"], "created": at - r["request"], "seconds": r["seconds"],
               "answer": r.get("answer", ""), "journal": r["journal"], "approvals": None,
               "memory": {"journal": r["journal"]}, "actions": [],
               "stats": {"model_calls": r["model_calls"], "tool_calls": r["tool_calls"], "tokens": r["tokens"]}}
        rec["outcome"] = outcome(rec)
        out.append(rec)
    return out
