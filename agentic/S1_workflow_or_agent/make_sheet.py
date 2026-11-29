"""Build the S1 sheets: the first five requests (extraction) and the five Auditor requests.

    cd agentic/S1_workflow_or_agent && uv run python make_sheet.py
"""
import auditor_requests
import reprochem_requests
from workflow_or_agent import review, to_markdown

SHEETS = [
    (reprochem_requests.REQUESTS, "agent_sheet_requests.md",
     "ReproChem · Workflow or agent? Five real requests"),
    (auditor_requests.REQUESTS, "agent_sheet_auditor.md",
     "ReproChem Auditor · Workflow or agent? Five real requests"),
]


def build(requests: list, path: str, title: str) -> list[int]:
    """Write one sheet and return the request numbers where the checklist disagrees."""
    rows = review(requests)
    with open(path, "w", encoding="utf-8") as f:
        f.write(to_markdown(rows, title))
    return [r["n"] for r in rows if not r["agrees"]]


if __name__ == "__main__":
    for requests, path, title in SHEETS:
        print(path, "· checklist disagrees on:", build(requests, path, title) or "none")
