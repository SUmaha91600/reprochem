"""Langfuse tracing of the Auditor (S6-S7), following the Langfuse quickstart for LangChain/LangGraph.

On when LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY (and LANGFUSE_HOST if not the EU cloud)
are in .env; otherwise every function here does nothing and only the local trace runs.
The callback sees what the agent model sees: the request, the card values, the findings
and corpus passages. The report itself never goes to the agent model, so not to Langfuse.
"""
from __future__ import annotations

import os


def enabled() -> bool:
    """True when both Langfuse keys are set."""
    return bool(os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY"))


def handler():
    """The Langfuse LangChain callback, or None when tracing is off."""
    if not enabled():
        return None
    from langfuse.langchain import CallbackHandler
    return CallbackHandler()


def flush() -> None:
    """Send the buffered events before the process ends."""
    if enabled():
        from langfuse import get_client
        get_client().flush()
