"""Tests of the code-enforced policy (no model, no network)."""
from __future__ import annotations

from agentic.auditor import policy
from agentic.auditor.memory import Run, lessons


def test_documents_only_by_corpus_id():
    run = Run(request="x")
    assert policy.load_document(run, "../../.env").startswith("REFUSED")
    assert policy.load_document(run, "/etc/passwd").startswith("REFUSED")
    assert policy.load_document(run, "2999.99999").startswith("REFUSED")


def test_audit_needs_a_card_and_check_needs_an_audit():
    run = Run(request="x")
    assert policy.require_card(run, "2311.01704").startswith("REFUSED")
    assert policy.check_allowed(run).startswith("REFUSED")
    run.audits["2311.01704"] = {"findings": []}
    assert policy.check_allowed(run) is None
    run.checks.append({"params": {}, "approved": False, "result": None})
    assert policy.check_allowed(run).startswith("REFUSED")


def test_search_budget():
    run = Run(request="x")
    run.searches = [{"query": "q", "metal": None, "passages": []}] * 4
    assert policy.search_allowed(run).startswith("REFUSED")


def test_step_budget():
    run = Run(request="x")
    run.model_calls = 8
    assert policy.budget_exceeded(run) == "8 model calls"


def test_private_documents_keep_only_local_models():
    models = [{"name": "remote"}, {"name": "local", "local": True}]
    assert [m["name"] for m in policy.allowed_models(Run(request="x", internal={"upload-0000aaaa"}), models)] == ["local"]
    assert len(policy.allowed_models(Run(request="x"), models)) == 2


def test_private_report_gets_no_langfuse_callback(monkeypatch):
    from agentic.auditor import langfuse_tracing
    from agentic.auditor.session import Session
    fake = object()
    monkeypatch.setattr(langfuse_tracing, "handler", lambda: fake)
    assert fake not in Session("x", internal={"upload-0000aaaa"}).cfg["callbacks"]
    assert fake in Session("x").cfg["callbacks"]


def test_lessons_file_has_the_seed_sections():
    block = lessons().prompt_block()
    assert "def2" in block and "To review" not in block


def test_mcp_server_gets_no_secret(monkeypatch):
    from agentic.auditor.mcp_session import server_env
    monkeypatch.setenv("SOME_API_KEY", "x")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "y")
    env = server_env()
    assert "SOME_API_KEY" not in env and "LANGFUSE_SECRET_KEY" not in env and "PATH" in env
