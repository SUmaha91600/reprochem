"""Request-scoped agent metrics, with an optional Langfuse export."""

from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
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

    def usage(self, input_tokens: int | None, output_tokens: int | None) -> None:
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


@dataclass
class RequestTrace:
    request: int
    langfuse: object | None = None
    trace_id: str | None = None
    seconds: float = 0.0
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


@contextmanager
def trace_request(number: int, langfuse=None):
    trace = RequestTrace(number, langfuse)
    token = _current.set(trace)
    try:
        with observe(f"ReproChem request {number}", "request"):
            yield trace
    finally:
        _current.reset(token)


@contextmanager
def observe(name: str, kind: str, model: str | None = None):
    trace = _current.get()
    if trace is None:
        yield None
        return

    kwargs = {"model": model} if kind == "generation" else {}
    span = nullcontext()
    if trace.langfuse is not None:
        as_type = kind if kind in ("generation", "tool") else "span"
        span = trace.langfuse.start_as_current_observation(name=name, as_type=as_type, **kwargs)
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
        finally:
            event.seconds = round(perf_counter() - start, 3)
            if kind == "request":
                trace.seconds = event.seconds
            else:
                trace.record(event)
            if remote is not None:
                if event.error:
                    remote.update(level="ERROR", status_message=event.error)
                if kind == "generation":
                    usage = {k: v for k, v in (("input", event.input_tokens),
                                               ("output", event.output_tokens)) if v is not None}
                    if usage:
                        remote.update(usage_details=usage)
    if failure is not None:
        raise failure
