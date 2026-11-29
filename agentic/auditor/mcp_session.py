"""One MCP connection to server.py for a whole request, usable from synchronous tools.

The S5 agent opened a new server process for every call; here the server starts
once per request (the corpus index and the student load once), on a private
event loop in a background thread.
"""
from __future__ import annotations

import asyncio
import os
import re
import sys
import threading

from fastmcp import Client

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
        args = [str(settings.ROOT / "server.py")] + (["--allow-write"] if allow_write else [])
        cfg = {"mcpServers": {"reprochem": {"command": sys.executable, "args": args,
                                            "env": server_env(), "cwd": str(settings.ROOT)}}}
        self.timeout = timeout
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()
        self.client = Client(cfg)
        self._run(self.client.__aenter__())

    def _run(self, coro):
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(self.timeout)

    def call(self, name: str, args: dict) -> dict:
        """Call one tool; a tool error comes back as {"error": ...} for the agent to read."""
        try:
            return self._run(self.client.call_tool(name, args)).structured_content or {}
        except Exception as err:                                       # noqa: BLE001
            return {"error": f"{type(err).__name__}: {str(err)[:300]}"}

    def close(self) -> None:
        """Stop the server process and the event loop."""
        try:
            self._run(self.client.__aexit__(None, None, None))
        finally:
            self.loop.call_soon_threadsafe(self.loop.stop)
            self.thread.join(timeout=5)
