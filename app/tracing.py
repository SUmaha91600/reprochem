"""Request-scoped metrics and opt-in Langfuse export of data summaries."""

import os
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from threading import Lock
from time import perf_counter


@dataclass
class Observation:
    name: str
    kind: str
    seconds: float = 0.0
    input_tokens: int | None = None
    output_tokens: int | None = None
    error: str | None = None
    output: dict | None = None

    def usage(self, input_tokens: int | None, output_tokens: int | None) -> None:
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


@dataclass
class RequestTrace:
    request: int | None = None
    langfuse: object | None = None
    trace_id: str | None = None
    seconds: float = 0.0
    output: dict | None = None
    observations: list[Observation] = field(default_factory=list)
    _lock: Lock = field(default_factory=Lock, repr=False)

    def record(self, event: Observation) -> None:
        with self._lock:
            self.observations.append(event)

    def summary(self) -> dict:
        calls = [event for event in self.observations if event.kind == "generation"]
        counted = [event for event in calls
                   if event.input_tokens is not None and event.output_tokens is not None]
        return {
            "request": self.request,
            "trace_id": self.trace_id,
            "model_calls": len(calls),
            "tool_calls": sum(event.kind == "tool" for event in self.observations),
            "mcp_calls": sum(event.kind == "mcp" for event in self.observations),
            "total_tokens": sum(event.input_tokens + event.output_tokens for event in counted)
            if len(counted) == len(calls) else None,
            "model_calls_with_token_counts": len(counted),
            "seconds": round(self.seconds, 3),
            "observations": [asdict(event) for event in self.observations],
        }


_current: ContextVar[RequestTrace | None] = ContextVar("reprochem_trace", default=None)
_OBSERVATION_TYPE = {
    "generation": "generation", "embedding": "embedding", "tool": "tool", "retriever": "retriever",
    "reflection": "chain", "validation": "evaluator",
}
_MODEL_OBSERVATIONS = {"generation", "embedding"}


@lru_cache(maxsize=1)
def langfuse_client():
    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        raise RuntimeError("Set LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY in .env first.")
    try:
        from langfuse import Langfuse
    except ModuleNotFoundError as exc:
        if exc.name != "langfuse":
            raise
        raise RuntimeError("Install the tracing extra with uv sync --extra tracing.") from None
    from opentelemetry.sdk.trace import TracerProvider

    # The app uses explicit summaries on a dedicated provider. Framework
    # defaults capture raw prompts, arguments and results, including documents.
    return Langfuse(environment=os.getenv("LANGFUSE_TRACING_ENVIRONMENT", "development"),
                    tracer_provider=TracerProvider())


def tracing_enabled() -> bool:
    return os.getenv("REPROCHEM_LANGFUSE") == "1"


@contextmanager
def trace_request(number: int, langfuse=None):
    trace = RequestTrace(number, langfuse)
    with _trace_scope(trace, "reprochem.agent.run", "agent", "agent", {"scenario": number}):
        yield trace


@contextmanager
def trace_entry(name: str, kind: str, feature: str, input_summary: dict):
    """Open a root at a standalone entry point, or reuse the caller's trace."""
    if _current.get() is not None or not tracing_enabled():
        yield None
        return
    trace = RequestTrace(langfuse=langfuse_client())
    with _trace_scope(trace, name, kind, feature, input_summary):
        yield trace


@contextmanager
def _trace_scope(trace: RequestTrace, name: str, kind: str, feature: str, input_summary: dict):
    token = _current.set(trace)
    try:
        with observe(name, "request", input_summary=input_summary, observation_type=kind) as event:
            attributes = nullcontext()
            if trace.langfuse is not None:
                from langfuse import propagate_attributes

                attributes = propagate_attributes(tags=[feature], trace_name=name)
            with attributes:
                try:
                    yield
                finally:
                    event.output = trace.output
    finally:
        _current.reset(token)


@contextmanager
def observe(name: str, kind: str, model: str | None = None, *,
            input_summary: dict | None = None, observation_type: str | None = None):
    trace = _current.get()
    if trace is None:
        yield None
        return

    kwargs = {"model": model} if kind in _MODEL_OBSERVATIONS else {}
    span = nullcontext()
    if trace.langfuse is not None:
        as_type = observation_type or _OBSERVATION_TYPE.get(kind, "span")
        span = trace.langfuse.start_as_current_observation(name=name, as_type=as_type,
                                                          input=input_summary, **kwargs)
    event = Observation(name, kind)
    start = perf_counter()
    failure = None
    with span as remote:
        if kind == "request" and remote is not None:
            trace.trace_id = remote.trace_id
        try:
            yield event
        except Exception as exc:
            # Keep provider errors and any embedded content out of the export.
            failure = exc
            event.error = type(exc).__name__
            event.output = {"outcome": "error"}
        finally:
            event.seconds = round(perf_counter() - start, 3)
            if kind == "request":
                trace.seconds = event.seconds
            else:
                trace.record(event)
            if remote is not None:
                if event.output is not None:
                    remote.update(output=event.output)
                if event.error:
                    remote.update(level="ERROR", status_message=event.error)
                if kind in _MODEL_OBSERVATIONS:
                    usage = {k: v for k, v in (("input", event.input_tokens),
                                               ("output", event.output_tokens)) if v is not None}
                    if usage:
                        remote.update(usage_details=usage)
    if failure is not None:
        raise failure
