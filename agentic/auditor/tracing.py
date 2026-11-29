"""Tracing of every step: model calls, tool calls, tokens and durations.

LocalTrace is a LangChain callback, always on: the trace of each run is saved
with its result, so every number of the evaluation can be recomputed offline.
"""
from __future__ import annotations

import time
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler


class LocalTrace(BaseCallbackHandler):
    """Collects one event per model call and per tool call, with tokens and seconds."""

    def __init__(self) -> None:
        self.events: list[dict] = []
        self._start: dict[UUID, float] = {}

    def on_chat_model_start(self, serialized: dict, messages: list, *, run_id: UUID, **kw: Any) -> None:
        self._start[run_id] = time.time()

    def on_llm_end(self, response: Any, *, run_id: UUID, **kw: Any) -> None:
        gen = response.generations[0][0]
        msg = getattr(gen, "message", None)
        usage = (getattr(msg, "usage_metadata", None) or {}) if msg else {}
        meta = (getattr(msg, "response_metadata", None) or {}) if msg else {}
        usage_raw = meta.get("token_usage") or {}
        self.events.append({
            "type": "model", "model": meta.get("model_name") or meta.get("model"),
            # OpenRouter returns the real cost of each call (usage.include) and a generation id
            # whose provider can be checked afterwards; direct Groq calls have neither.
            "cost_usd": usage_raw.get("cost"), "generation_id": meta.get("id"),
            "input_tokens": usage.get("input_tokens", 0), "output_tokens": usage.get("output_tokens", 0),
            "tool_calls": [c["name"] for c in (getattr(msg, "tool_calls", None) or [])],
            "seconds": round(time.time() - self._start.pop(run_id, time.time()), 2)})

    def on_llm_error(self, error: BaseException, *, run_id: UUID, **kw: Any) -> None:
        self.events.append({"type": "model_error", "error": f"{type(error).__name__}: {str(error)[:200]}",
                            "seconds": round(time.time() - self._start.pop(run_id, time.time()), 2)})

    def on_tool_start(self, serialized: dict, input_str: str, *, run_id: UUID, **kw: Any) -> None:
        self._start[run_id] = time.time()
        self.events.append({"type": "tool", "name": serialized.get("name"), "args": input_str[:300]})

    def on_tool_end(self, output: Any, *, run_id: UUID, **kw: Any) -> None:
        for e in reversed(self.events):
            if e["type"] == "tool" and "seconds" not in e:
                e["seconds"] = round(time.time() - self._start.pop(run_id, time.time()), 2)
                e["output"] = str(getattr(output, "content", output))[:300]
                break

    def on_tool_error(self, error: BaseException, *, run_id: UUID, **kw: Any) -> None:
        # A tool paused by LangGraph's interrupt() raises GraphInterrupt and runs again on resume:
        # the paused start is marked so it is not counted as a second call.
        for e in reversed(self.events):
            if e["type"] == "tool" and "seconds" not in e:
                e["seconds"] = round(time.time() - self._start.pop(run_id, time.time()), 2)
                e["interrupted"] = type(error).__name__ == "GraphInterrupt"
                e["error"] = None if e["interrupted"] else f"{type(error).__name__}: {str(error)[:200]}"
                break

    def summary(self) -> dict:
        """Totals of the run: model calls, tool calls, tokens, models used."""
        models = [e for e in self.events if e["type"] == "model"]
        tools = [e for e in self.events if e["type"] == "tool" and not e.get("interrupted")]
        return {"model_calls": len(models), "model_errors": sum(e["type"] == "model_error" for e in self.events),
                "tool_calls": len(tools), "tools": [t["name"] for t in tools],
                "input_tokens": sum(e["input_tokens"] for e in models),
                "output_tokens": sum(e["output_tokens"] for e in models),
                "models_used": sorted({e["model"] for e in models if e["model"]}),
                "real_cost_usd": (round(sum(e["cost_usd"] for e in models), 8)
                                  if models and all(e.get("cost_usd") is not None for e in models) else None),
                "generation_ids": [e["generation_id"] for e in models if e.get("generation_id")]}
