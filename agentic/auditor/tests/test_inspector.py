"""Tests of the run inspector: request composition, timeline, store, runner and server (no model, no network)."""
from __future__ import annotations

import json
import threading
import time
import urllib.request

import pytest

from agentic.auditor.inspector import jobs, server, store, timeline
from agentic.auditor.memory import Run

CARD = {"paper_id": "2111.04169", "task": "single_point",
        **{f: {"value": "NOT_FOUND", "citation": None} for f in timeline.FIELDS}}
CARD["functional"] = {"value": "CAM-B3LYP", "citation": {"chunk_id": "2111.04169#4", "quote": "using CAM-B3LYP with LANL2def-DZV",
                                                         "score": 1.0, "verified": True}}
AUDIT = {"paper_id": "2111.04169", "findings": [{"rule": "G1", "name": "charge", "severity": "high", "message": "Charge not stated",
         "evidence": "charge = NOT_FOUND", "fix_hint": "state the charge", "source": {"citation": "Doe 2020"}}],
         "metal": {"elements": {"Ir": 3}}, "rules_run": ["G1"], "rules_skipped": {}, "card_warnings": []}


class FakeSession:
    """Session stand-in: one search, then a check that waits for approval."""

    def __init__(self, request, docs=None, internal=None, tags=None):
        self.run = Run(request=request, docs=dict(docs or {}), internal=set(internal or ()))
        self.approvals, self._pending, self.answer = [], None, ""

    def start(self):
        self.run.searches.append({"query": "Ir protocol", "metal": "Ir", "note": "",
                                  "passages": [{"passage_id": "2604.17536#13", "paper_id": "2604.17536",
                                                "title": "TD-DFT", "text": "wB97X-D/def2-TZVP"}]})
        self.run.journal.add("search_protocols", True, "'Ir protocol' -> 1 passages ")
        self.run.refusals.append({"after": 1, "at": 1.0, "tool": "search_protocols", "reason": "REFUSED: search budget used"})
        self._pending = {"action": "run_check", "functional": "wB97X-D", "basis": "def2-SVP", "charge": 0,
                         "multiplicity": 1, "smiles": "O"}
        return {"status": "needs_approval", "approval": self._pending}

    def resume(self, approved):
        self.approvals.append({"request": self._pending, "approved": approved, "after": 1, "at": 2.0})
        self.run.journal.add("run_check", False, "refused by the reviewer")
        self.run.journal.add("verify", True, "citations ok")
        self.answer = "**Fix** use wB97X-D [2604.17536#13]."
        return {"status": "done", "answer": self.answer}

    def result(self):
        r = self.run
        return {"answer": self.answer, "approvals": self.approvals, "fallback_used": False,
                "summary": {"model_calls": 3, "tool_calls": 2, "input_tokens": 100, "output_tokens": 50, "models_used": ["fake"]},
                "memory": {"journal": r.journal.entries, "refusals": r.refusals, "searches": r.searches, "checks": r.checks}}


def wait_for(runner, run_id, status, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        rec = runner.view(run_id)
        if rec["status"] == status:
            return rec
        time.sleep(0.02)
    raise AssertionError(f"run stayed {runner.view(run_id)['status']}, expected {status}")


@pytest.fixture
def runner(tmp_path, monkeypatch):
    import agentic.auditor.corpus as corpus
    monkeypatch.setattr(corpus, "read_paper", lambda pid: "We used CAM-B3LYP with LANL2def-DZV for Ir(III).")
    monkeypatch.setattr(corpus, "titles", lambda: {"2111.04169": "Ir(III) emitters"})
    return jobs.Runner(store.Store(tmp_path / "runs", recorded=None), extract=lambda md, pid: CARD,
                       audit=lambda card, md: AUDIT, session_cls=FakeSession)


def test_compose_always_audits_and_names_the_report():
    text = jobs.compose("2111.04169", ["check", "fixes"], "")
    assert text.startswith("Audit report 2111.04169.") and text.endswith("Report: 2111.04169.")
    assert "cited fix" in text and "PySCF check" in text
    assert jobs.compose("2111.04169", [], "Is the metal treated correctly?").count("?") == 1


def test_recorded_trace_4_shows_both_rejected_checks_after_inferred_approvals():
    rec = store.load_recorded(store.RECORDED)[3]
    nodes = timeline.build(rec)["nodes"]
    titles = [n["title"] for n in nodes]
    assert titles.count("Check rejected") == 2 and titles.count("Approval") == 2
    assert titles.index("Approval") < titles.index("Check rejected") and titles[-1] == "Answer"
    assert rec["outcome"] == "Checks rejected"


def test_analysis_then_follow_up_with_approval(runner):
    run_id = runner.start_analysis("2111.04169", private=False)
    rec = wait_for(runner, run_id, "ready")
    assert [s["step"] for s in rec["analysis"]] == ["extract_card", "audit_protocol"] and rec["outcome"] == "1 finding"
    runner.follow_up(run_id, ["fixes", "check"], "")
    rec = wait_for(runner, run_id, "needs_approval")
    assert rec["pending"]["functional"] == "wB97X-D"
    graph = timeline.build(rec)
    assert graph["nodes"][-1]["kind"] == "approval" and any(n["kind"] == "policy" for n in graph["nodes"])
    runner.decide(run_id, False)
    rec = wait_for(runner, run_id, "done")
    kinds = [n["kind"] for n in timeline.build(rec)["nodes"]]
    assert kinds == ["extract", "audit", "search", "policy", "approval", "verified", "result"]
    search = timeline.build(rec)["nodes"][2]
    assert search["data"]["passages"][0]["cited"] is True
    with pytest.raises(ValueError):
        runner.follow_up(run_id, ["fixes"], "")          # one follow-up per run


def test_private_runs_never_reach_disk(runner, tmp_path):
    run_id = runner.start_analysis("2111.04169", private=True)
    wait_for(runner, run_id, "ready")
    public = runner.start_analysis("2111.04169", private=False)
    wait_for(runner, public, "ready")
    saved = {p.stem for p in (tmp_path / "runs").glob("*.json")}
    assert public in saved and run_id not in saved


def test_follow_up_needs_an_action_or_a_question(runner):
    run_id = runner.start_analysis("2111.04169", private=False)
    wait_for(runner, run_id, "ready")
    with pytest.raises(ValueError):
        runner.follow_up(run_id, ["delete_everything"], "  ")


def test_uploads_are_bounded_and_typed():
    with pytest.raises(ValueError):
        jobs.upload_markdown("report.exe", b"MZ")
    with pytest.raises(ValueError):
        jobs.upload_markdown("report.md", b"x" * (jobs.MAX_UPLOAD_BYTES + 1))
    pid, text = jobs.upload_markdown("report.md", b"# Methods\nB3LYP/def2-SVP")
    assert pid.startswith("upload-") and "B3LYP" in text


def test_server_serves_api_and_refuses_paths_outside_web(runner):
    httpd = server.serve(0, runner)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        assert httpd.server_address[0] == "127.0.0.1"
        assert b"vendor.js" in urllib.request.urlopen(base + "/").read()
        req = urllib.request.Request(base + "/api/analyses", data=json.dumps({"paper_id": "2111.04169"}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        run_id = json.loads(urllib.request.urlopen(req).read())["id"]
        wait_for(runner, run_id, "ready")
        view = json.loads(urllib.request.urlopen(f"{base}/api/runs/{run_id}").read())
        assert view["card"]["functional"]["value"] == "CAM-B3LYP" and view["findings"][0]["rule"] == "G1"
        for bad in ("/../server.py", "/%2e%2e/server.py", "/..%2fjobs.py"):
            with pytest.raises(urllib.error.HTTPError) as err:
                urllib.request.urlopen(base + bad)
            assert err.value.code == 404
    finally:
        httpd.shutdown()


def test_report_draws_every_step_of_a_traced_run():
    from agentic.auditor.inspector import report
    rec = store.load_recorded(store.RECORDED)[3]
    html = report.render(rec, page=True)
    assert html.startswith("<!doctype html>") and html.count('<a href="#rc-s') == 11 and "<script" not in html


def test_report_escapes_text():
    from agentic.auditor.inspector import report
    rec = {"journal": [{"n": 1, "step": "verify", "ok": True, "detail": "citations ok"}],
           "answer": "**Fix** <script>alert(1)</script> [2604.17536#13]", "request": "<img src=x onerror=alert(1)>"}
    html = report.render(rec)
    assert "<script>alert" not in html and "&lt;script&gt;" in html and "<img" not in html


def test_report_shows_a_pending_check_from_a_session_result():
    from agentic.auditor.inspector import report
    s = FakeSession("Audit report 2111.04169.")
    step = s.start()
    rec = report.from_result({"answer": "", "approvals": [], "memory": {"journal": s.run.journal.entries,
                              "searches": s.run.searches, "refusals": s.run.refusals}}, pending=step["approval"])
    assert timeline.build(rec)["nodes"][-1]["caption"] == "wB97X-D · waiting"
