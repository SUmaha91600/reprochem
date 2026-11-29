"""Call the ReproChem MCP server the way the S3 notebook does (fastmcp.Client + mcpServers).

    uv run python agentic/auditor/mcp_client_demo.py              # read tools only
    uv run python agentic/auditor/mcp_client_demo.py --allow-write

Lists the tools, then calls search_protocols and audit_protocol on report
2311.01704 with the card the student extracted (agentic/results/cards_student.jsonl),
so no model is loaded. Writes agentic/results/mcp_demo.json.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from fastmcp import Client

ROOT = Path(__file__).resolve().parents[2]
PAPER = "2311.01704"


def server_config(allow_write: bool) -> dict:
    """Claude-Desktop-style config, as in the S3 notebook."""
    args = [str(ROOT / "server.py")] + (["--allow-write"] if allow_write else [])
    return {"mcpServers": {"reprochem": {"command": sys.executable, "args": args,
                                         "env": {"FASTMCP_LOG_LEVEL": "WARNING"}, "cwd": str(ROOT)}}}


def student_card(paper_id: str) -> dict:
    """The card the student extracted for this paper."""
    for line in (ROOT / "agentic/results/cards_student.jsonl").read_text().splitlines():
        row = json.loads(line)
        if row["paper_id"] == paper_id:
            return row["card"]
    raise KeyError(paper_id)


async def main(allow_write: bool) -> dict:
    """List the tools and call the two Auditor read tools."""
    async with Client(server_config(allow_write)) as mc:
        tools = await mc.list_tools()
        search = await mc.call_tool("search_protocols", {"query": "Ru(II) complex LANL2DZ basis B3LYP",
                                                         "metal": "Ru", "exclude_paper": PAPER})
        md = (ROOT / "data/papers/md" / f"{PAPER}.md").read_text(encoding="utf-8")
        audit = await mc.call_tool("audit_protocol", {"markdown": md, "paper_id": PAPER,
                                                      "card": student_card(PAPER)})
    return {"allow_write": allow_write, "tools": [t.name for t in tools],
            "search_protocols": search.structured_content, "audit_protocol": audit.structured_content}


if __name__ == "__main__":
    out = asyncio.run(main("--allow-write" in sys.argv))
    path = ROOT / "agentic/results/mcp_demo.json"
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("tools:", out["tools"])
    print("passages:", [p["paper_id"] for p in out["search_protocols"]["passages"]])
    print("findings:", [(f["rule"], f["severity"]) for f in out["audit_protocol"]["findings"]],
          "| warnings:", out["audit_protocol"]["card_warnings"])
