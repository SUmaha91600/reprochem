"""The runs the inspector starts: the automatic analysis, then an optional agent follow-up.

Analysis   extract the card (local student) and audit it (sourced rules), in this
           process, with no agent model and no prompt: every request needs these two steps.
Follow-up  the Auditor agent (session.py) on a request composed from the chosen
           actions, seeded with the card and audit, so the student does not read the
           report twice. It runs in a thread; its journal is read live while it runs,
           and it pauses on each PySCF check until the reviewer answers.
"""
from __future__ import annotations

import hashlib
import tempfile
import threading
import time
import uuid
from pathlib import Path

from .store import Store

ACTIONS = {
    "fixes": "Propose a cited fix from similar systems in our corpus for every finding.",
    "check": "After I approve, run a small PySCF check of the fixed protocol.",
}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_QUESTION_CHARS = 600


def compose(paper_id: str, actions: list[str], question: str) -> str:
    """The request sent to the agent, from the actions ticked and the optional question."""
    parts = [f"Audit report {paper_id}."] + [ACTIONS[a] for a in ACTIONS if a in actions]
    if question.strip():
        parts.append(question.strip()[:MAX_QUESTION_CHARS])
    return " ".join(parts) + f" Report: {paper_id}."


def upload_markdown(name: str, data: bytes) -> tuple[str, str]:
    """Convert an uploaded file to markdown; its id is the hash the policy accepts (upload-xxxxxxxx)."""
    from app.ingest import SUPPORTED, to_markdown
    suffix = Path(name).suffix.lower()
    # ── SAFEGUARD S36 · bounded uploads of known formats only (LLM10) ── tested by: test_inspector.py
    #    Above 10 MB or with an extension app/ingest.py does not convert, the upload is refused before parsing.
    if len(data) > MAX_UPLOAD_BYTES or suffix not in SUPPORTED:
        raise ValueError(f"upload refused: {suffix or 'no extension'}, {len(data)} bytes "
                         f"(formats {', '.join(sorted(SUPPORTED))}, at most 10 MB)")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"report{suffix}"
        path.write_bytes(data)
        text = to_markdown(path)
    return "upload-" + hashlib.sha256(text.encode()).hexdigest()[:8], text


class Runner:
    """Starts analyses and follow-ups; keeps each run's report text and paused session in memory."""

    def __init__(self, store: Store, extract=None, audit=None, session_cls=None):
        self.store = store
        self._extract, self._audit, self._session_cls = extract, audit, session_cls
        self.docs: dict[str, str] = {}          # run id -> report markdown (never written to disk)
        self.sessions: dict[str, object] = {}   # run id -> Session while the agent runs or waits
        self.model_lock = threading.Lock()      # one student extraction at a time

    # ── analysis ──────────────────────────────────────────────────
    def start_analysis(self, paper_id: str | None, private: bool, upload: tuple[str, bytes] | None = None) -> str:
        """Create the run and extract + audit in the background; returns the run id."""
        if upload:
            paper_id, markdown = upload_markdown(*upload)
            title = Path(upload[0]).name
        else:
            from agentic.auditor.corpus import read_paper, titles
            markdown, title = read_paper(paper_id or ""), titles().get(paper_id or "", paper_id)
        run_id = uuid.uuid4().hex[:10]
        self.docs[run_id] = markdown
        self.store.put({"id": run_id, "source": "live", "paper_id": paper_id, "title": title, "private": private,
                        "status": "extracting", "created": time.time(), "analysis": [], "actions": []})
        threading.Thread(target=self._analyse, args=(run_id,), daemon=True).start()
        return run_id

    def _analyse(self, run_id: str) -> None:
        rec, t0 = self.store.get(run_id), time.time()
        pid, md = rec["paper_id"], self.docs[run_id]
        try:
            extract, audit = self._extract or _default_extract, self._audit or _default_audit
            with self.model_lock:
                card = extract(md, pid)
            missing = [f for f in ("functional", "basis", "dispersion", "solvation", "charge", "multiplicity",
                                   "software") if card[f]["value"] == "NOT_FOUND"]
            steps = [{"step": "extract_card", "ok": True, "detail": f"{pid}: missing {missing}"}]
            self.store.update(run_id, status="auditing", card=card, analysis=steps)
            result = audit(card, md)
            steps.append({"step": "audit_protocol", "ok": True,
                          "detail": f"{pid}: {[f['rule'] for f in result['findings']]}"})
            self.store.update(run_id, status="ready", audit=result, analysis=steps,
                              seconds=round(time.time() - t0, 1))
        except Exception as err:                                           # noqa: BLE001
            self.store.update(run_id, status="error", error=f"{type(err).__name__}: {str(err)[:300]}",
                              seconds=round(time.time() - t0, 1))

    # ── follow-up ─────────────────────────────────────────────────
    def follow_up(self, run_id: str, actions: list[str], question: str) -> dict:
        """Start the agent on the chosen actions; only once per run, after the analysis."""
        rec = self.store.get(run_id)
        if not rec or rec.get("status") != "ready":
            raise ValueError("a follow-up starts once, after the analysis is ready")
        actions = [a for a in actions if a in ACTIONS]
        if not actions and not question.strip():
            raise ValueError("choose an action or ask a question")
        md = self.docs.get(run_id) or self._reload(rec)
        request = compose(rec["paper_id"], actions, question)
        session_cls = self._session_cls or _default_session()
        pid = rec["paper_id"]
        s = session_cls(request, docs={pid: md}, internal={pid} if rec.get("private") else set(), tags=["inspector"])
        s.run.cards[pid], s.run.audits[pid] = rec["card"], rec["audit"]
        self.sessions[run_id] = s
        rec = self.store.update(run_id, status="running", request=request, actions=actions,
                                question=question.strip()[:MAX_QUESTION_CHARS], followup_started=time.time())
        threading.Thread(target=self._drive, args=(run_id, s.start), daemon=True).start()
        return rec

    def decide(self, run_id: str, approved: bool) -> dict:
        """The reviewer's answer to the pending PySCF check."""
        s = self.sessions.get(run_id)
        rec = self.store.get(run_id)
        if s is None or not rec or rec.get("status") != "needs_approval":
            raise ValueError("no check is waiting for approval on this run")
        rec = self.store.update(run_id, status="running", pending=None)
        threading.Thread(target=self._drive, args=(run_id, lambda: s.resume(approved)), daemon=True).start()
        return rec

    def _drive(self, run_id: str, step_fn) -> None:
        """Run the agent until it answers or pauses, then save what it did."""
        s = self.sessions[run_id]
        step = step_fn()
        if step["status"] == "needs_approval":
            self.store.update(run_id, status="needs_approval", pending=step["approval"], **self._live(s))
            return
        res = s.result()
        rec = self.store.get(run_id)
        self.sessions.pop(run_id, None)
        mem = res["memory"]
        self.store.update(run_id, status="done", answer=res["answer"], journal=mem["journal"],
                          approvals=res["approvals"], refusals=mem.get("refusals", []),
                          memory={k: mem[k] for k in ("searches", "checks", "journal", "refusals") if k in mem},
                          stats={"model_calls": res["summary"]["model_calls"], "tool_calls": res["summary"]["tool_calls"],
                                 "tokens": res["summary"]["input_tokens"] + res["summary"]["output_tokens"],
                                 "models": res["summary"]["models_used"], "fallback_used": res["fallback_used"]},
                          seconds=round((rec.get("seconds") or 0) + time.time() - rec["followup_started"], 1))

    @staticmethod
    def _live(s) -> dict:
        r = s.run
        return {"journal": list(r.journal.entries), "approvals": list(s.approvals), "refusals": list(r.refusals),
                "memory": {"searches": list(r.searches), "checks": list(r.checks), "refusals": list(r.refusals)}}

    def view(self, run_id: str) -> dict | None:
        """The run record, with the agent's progress so far while it runs."""
        rec = self.store.get(run_id)
        s = self.sessions.get(run_id)
        if rec and s is not None and rec.get("status") == "running":
            rec.update(self._live(s))
        return rec

    def _reload(self, rec: dict) -> str:
        if rec["paper_id"].startswith("upload-"):
            raise ValueError("the uploaded report is no longer in memory: add it again")
        from agentic.auditor.corpus import read_paper
        return read_paper(rec["paper_id"])


def _default_extract(markdown: str, paper_id: str) -> dict:
    from agentic.auditor.extraction import extract_card
    card, _ = extract_card(markdown, paper_id)
    return card.model_dump()


def _default_audit(card: dict, markdown: str) -> dict:
    from agentic.auditor.rules import audit
    from app.schema import MethodCard
    return audit(MethodCard.model_validate(card), markdown).model_dump()


def _default_session():
    from agentic.auditor.session import Session
    return Session
