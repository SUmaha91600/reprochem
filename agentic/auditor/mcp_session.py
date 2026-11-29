"""One MCP connection to server.py for a whole request, usable from synchronous tools.

The S5 agent opened a new server process for every call; here the server starts
once per request (the corpus index and the student load once), on a private
event loop in a background thread.

One task owns the whole `async with Client(...)` block and waits for a stop event,
and the transport is built with keep_alive=False so the server stops with the request.
"""
from __future__ import annotations

import asyncio
import os
import re
import sys
import threading

from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport

from agentic.auditor import settings

SECRET_NAME = re.compile(r"KEY|SECRET|TOKEN|PASSWORD", re.I)


def server_env() -> dict[str, str]:
    """The environment of the server process, without any secret.

    ── SAFEGUARD S31 · the MCP server never receives an API key (LLM02, least privilege) ── tested by: test_policy.py
       The server reads documents and runs PySCF; it calls no remote API, so keys stay in the agent process.
    """
    env = {k: v for k, v in os.environ.items() if not SECRET_NAME.search(k)}
    env["FASTMCP_LOG_LEVEL"] = "WARNING"
    return env


class MCPSession:
    """A started MCP client; call() blocks until the tool answers."""

    def __init__(self, allow_write: bool = True, timeout: float = 600):
        # keep_alive=False: fastmcp keeps a stdio server running after the client leaves unless told
        # otherwise; here each request must end with its server (S9 runs left one orphan per run).
        self.transport = PythonStdioTransport(str(settings.ROOT / "server.py"),
                                              args=["--allow-write"] if allow_write else [],
                                              env=server_env(), cwd=str(settings.ROOT),
                                              python_cmd=sys.executable, keep_alive=False)
        self.timeout = timeout
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()
        self.client: Client | None = None
        self._ready = threading.Event()
        self._stop = asyncio.Event()
        self._main = asyncio.run_coroutine_threadsafe(self._hold(), self.loop)
        if not self._ready.wait(timeout=120):
            raise RuntimeError("the MCP server did not start in 120 s")

    async def _hold(self) -> None:
        """Open the client, signal readiness, keep it open until close() sets the stop event."""
        self._stop = asyncio.Event()
        try:
            async with Client(self.transport) as client:
                self.client = client
                self._ready.set()
                await self._stop.wait()
        finally:
            self._ready.set()       # never leave __init__ waiting if the start failed

    def call(self, name: str, args: dict) -> dict:
        """Call one tool; a tool error comes back as {"error": ...} for the agent to read."""
        if self.client is None:
            return {"error": "MCP server not started"}
        try:
            fut = asyncio.run_coroutine_threadsafe(self.client.call_tool(name, args), self.loop)
            return fut.result(self.timeout).structured_content or {}
        except Exception as err:                                       # noqa: BLE001
            return {"error": f"{type(err).__name__}: {str(err)[:300]}"}

    def close(self) -> None:
        """Leave the client block (this stops the server process), then stop the loop."""
        try:
            self.loop.call_soon_threadsafe(self._stop.set)
            self._main.result(timeout=20)
        except Exception:                                              # noqa: BLE001
            pass
        finally:
            self.loop.call_soon_threadsafe(self.loop.stop)
            self.thread.join(timeout=5)
