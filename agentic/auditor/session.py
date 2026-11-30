"""One Auditor request as an object that can pause for approval and resume.

    s = Session(request); step = s.start()
    while step["status"] == "needs_approval":
        step = s.resume(decide(step["approval"]))
    result = s.result()

The command-line runner loops at once; the Gradio interface returns to the person
between start() and resume().
"""
from __future__ import annotations

import time
import uuid

from langgraph.types import Command

from agentic.auditor import langfuse_tracing, settings
from agentic.auditor.graph import build
from agentic.auditor.mcp_session import MCPSession
from agentic.auditor.memory import Run
from agentic.auditor.tools import make_tools
from agentic.auditor.tracing import LocalTrace


class Session:
    """The graph, the MCP connection, the trace and the short-term memory of one request."""

    def __init__(self, request: str, docs: dict[str, str] | None = None, internal: set[str] | None = None,
                 models: list[dict] | None = None, fallbacks: bool = True, tags: list[str] | None = None):
        self.models = models or settings.agent_models()
        if not fallbacks:
            self.models = self.models[:1]
        self.run = Run(request=request, docs=dict(docs or {}), internal=set(internal or ()))
        self.trace = LocalTrace()
        self.approvals: list[dict] = []
        self.answer = ""
        self.mcp: MCPSession | None = None
        # SAFEGUARD S34 · no Langfuse trace for a private report: the callback would send its card quotes off the laptop
        cloud = [] if self.run.internal else [h for h in [langfuse_tracing.handler()] if h]
        self.cfg = {"configurable": {"thread_id": str(uuid.uuid4())}, "recursion_limit": 40,
                    "callbacks": [self.trace] + cloud,
                    "metadata": {"langfuse_tags": tags or ["auditor"]}}
        self._pending: dict | None = None
        self._pending_at = 0   # journal length when the pending approval was asked

    def start(self) -> dict:
        """Run until the answer or the first approval request."""
        self.mcp = MCPSession(allow_write=True)
        try:
            self.app = build(self.run, make_tools(self.run, self.mcp), self.models)
            return self._step(self.app.invoke({"messages": [("user", self.run.request)]}, self.cfg))
        except Exception as err:                                           # noqa: BLE001
            return self._fail(err)

    def resume(self, approved: bool) -> dict:
        """Give the reviewer's decision on the pending check and continue."""
        self.approvals.append({"request": self._pending, "approved": bool(approved), "after": self._pending_at,
                               "at": time.time()})
        try:
            return self._step(self.app.invoke(Command(resume=bool(approved)), self.cfg))
        except Exception as err:                                           # noqa: BLE001
            return self._fail(err)

    def _step(self, out: dict) -> dict:
        if out.get("__interrupt__"):
            self._pending = out["__interrupt__"][0].value
            self._pending_at = len(self.run.journal.entries)
            return {"status": "needs_approval", "approval": self._pending}
        self.answer = out["messages"][-1].content or ""
        self.close()
        return {"status": "done", "answer": self.answer}

    def _fail(self, err: Exception) -> dict:
        self.answer = f"ERROR: {type(err).__name__}: {str(err)[:300]}"
        self.close()
        return {"status": "done", "answer": self.answer}

    def close(self) -> None:
        """Stop the MCP server and flush Langfuse (safe to call twice)."""
        if self.mcp is not None:
            self.mcp.close()
            self.mcp = None
        langfuse_tracing.flush()

    def result(self) -> dict:
        """Answer, trace summary, short-term memory and the model labels of the request."""
        summary = self.trace.summary()
        primary = self.models[0]["name"]
        r = self.run
        return {"request": r.request, "answer": self.answer, "seconds": r.seconds(), "approvals": self.approvals,
                "primary_model": primary, "primary_base_url": self.models[0]["base_url"],
                "private": bool(r.internal),
                "langfuse_trace_id": next((getattr(h, "last_trace_id", None) for h in self.cfg["callbacks"][1:]), None), "fallback_used": any(m != primary for m in summary["models_used"]),
                "trace": self.trace.events, "summary": summary,
                "memory": {"cards": r.cards, "audits": r.audits, "searches": r.searches, "checks": r.checks,
                           "journal": r.journal.entries, "refusals": r.refusals, "reflections": r.reflections,
                           "model_calls": r.model_calls, "tokens": r.tokens}}
