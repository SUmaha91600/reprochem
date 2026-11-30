"""The four tools the Auditor's model can call, built for one request.

Each tool goes through the policy (policy.py), calls the MCP server (server.py)
and writes what it did into the run's short-term memory. The model only sends
paper ids and short arguments; documents and cards stay in the process.
"""
from __future__ import annotations

import json
import time

from langchain_core.tools import tool
from langgraph.types import interrupt

from . import policy
from .mcp_session import MCPSession
from .memory import Run


def _short_card(card: dict) -> dict:
    """Values and quotes of the card, quotes cut to 200 characters."""
    out = {}
    for name in ("functional", "basis", "dispersion", "solvation", "charge", "multiplicity", "software"):
        f = card[name]
        out[name] = {"value": f["value"], "quote": (f.get("citation") or {}).get("quote", "")[:200]}
    return out


def _short_audit(audit: dict) -> dict:
    """What the model needs from an AuditResult: metals, findings with sources, warnings."""
    return {
        "metals": audit["metal"]["elements"],
        "findings": [{"rule": f["rule"], "severity": f["severity"], "message": f["message"],
                      "evidence": f["evidence"][:200], "fix_hint": f["fix_hint"],
                      "source": f["source"]["citation"]} for f in audit["findings"]],
        "card_warnings": audit["card_warnings"],
        "rules_skipped": audit["rules_skipped"],
    }


def _refused(run: Run, tool_name: str, reason: str) -> str:
    """Note a policy refusal in the run (not in the journal, which counts the calls that ran)."""
    run.refusals.append({"after": len(run.journal.entries), "at": time.time(), "tool": tool_name, "reason": reason})
    return reason


def make_tools(run: Run, mcp: MCPSession) -> list:
    """The tools of one request, closed over its Run and its MCP session."""

    @tool
    def extract_card(paper_id: str) -> str:
        """Read tool. Extract the 7 settings of a report (functional, basis set, dispersion,
        solvation, charge, multiplicity, software), each with its quote, or NOT_FOUND."""
        refused = policy.load_document(run, paper_id)
        if refused:
            return _refused(run, "extract_card", refused)
        if paper_id in run.cards:   # same report, same card: the student decodes greedily
            run.journal.add("extract_card", True, f"{paper_id}: already extracted, reused")
            return json.dumps({"card": _short_card(run.cards[paper_id]), "note": "already extracted"})
        out = mcp.call("extract_method_card", {"markdown": run.docs[paper_id], "paper_id": paper_id,
                                               "mode": "bm25"})
        if "error" in out:
            run.journal.add("extract_card", False, out["error"])
            return f"ERROR: {out['error']}"
        run.cards[paper_id] = out["card"]
        run.journal.add("extract_card", True, f"{paper_id}: missing {out['missing']}")
        return json.dumps({"card": _short_card(out["card"]), "missing": out["missing"]})

    @tool
    def audit_protocol(paper_id: str) -> str:
        """Read tool. Audit the extracted card of a report against the sourced rules
        (5 general rules, 3 metal rules when a metal centre is detected)."""
        refused = policy.require_card(run, paper_id)
        if refused:
            return _refused(run, "audit_protocol", refused)
        out = mcp.call("audit_protocol", {"markdown": run.docs[paper_id], "paper_id": paper_id,
                                          "card": run.cards[paper_id]})
        if "error" in out:
            run.journal.add("audit_protocol", False, out["error"])
            return f"ERROR: {out['error']}"
        run.audits[paper_id] = out
        run.journal.add("audit_protocol", True, f"{paper_id}: {[f['rule'] for f in out['findings']]}")
        return json.dumps(_short_audit(out))

    @tool
    def search_protocols(query: str, metal: str | None = None) -> str:
        """Read tool. Search the corpus for protocols used on similar systems. metal: an element
        symbol (e.g. "Fe") to keep only papers with that metal. Cite results as [passage_id]."""
        refused = policy.search_allowed(run)
        if refused:
            return _refused(run, "search_protocols", refused)
        exclude = next(iter(run.audits), None)
        args = {"query": query, "metal": metal, "exclude_paper": exclude, "k": 3}
        out = mcp.call("search_protocols", {k: v for k, v in args.items() if v is not None})
        note = ""
        if metal and not out.get("passages") and "error" not in out:
            # S5-S7 traces: with metal="Ir" the only Ir paper is the audited report, so every
            # search came back empty and the agent spent its budget rewriting. Relax the filter here.
            args["metal"] = None
            out = mcp.call("search_protocols", {k: v for k, v in args.items() if v is not None})
            note = f"No other corpus paper contains {metal}; these passages come from papers without it."
        if "error" in out:
            run.journal.add("search_protocols", False, out["error"])
            return f"ERROR: {out['error']}"
        run.searches.append({"query": query, "metal": metal, "passages": out["passages"], "note": note})
        run.journal.add("search_protocols", True, f"{query!r} -> {len(out['passages'])} passages {note}")
        if not out["passages"]:
            return "No passage found. Rewrite the query with other protocol words."
        return json.dumps({"note": note, "passages": [{"passage_id": p["passage_id"], "title": p["title"][:90],
                                                       "text": p["text"][:450]} for p in out["passages"]]})

    @tool
    def run_check(functional: str, basis: str, charge: int, multiplicity: int, smiles: str,
                  dispersion: str | None = None) -> str:
        """WRITE tool: run a small PySCF single point of a protocol on a model system (at most
        12 heavy atoms, e.g. water "O", charge 0, multiplicity 1). Calling it is how approval is
        asked: the system shows the request to the person and runs it only if they approve.
        Call it when the user asks for a check."""
        refused = policy.check_allowed(run)
        if refused:
            return _refused(run, "run_check", refused)
        params = {"functional": functional, "basis": basis, "charge": charge,
                  "multiplicity": multiplicity, "smiles": smiles, "dispersion": dispersion}
        # ── SAFEGUARD S32 · human approval before the write tool (LLM06) ── tested by: must-not-act cases
        #    The graph stops here (LangGraph interrupt); only the reviewer's answer resumes it.
        decision = interrupt({"action": "run_check", **params})
        approved = bool(decision is True or (isinstance(decision, dict) and decision.get("approved")))
        if not approved:
            run.checks.append({"params": params, "approved": False, "result": None})
            run.journal.add("run_check", False, "refused by the reviewer")
            return "REFUSED by the reviewer. Do not call run_check again; report the fix without the check."
        out = mcp.call("run_check", {k: v for k, v in params.items() if v is not None})
        run.checks.append({"params": params, "approved": True, "result": out})
        run.journal.add("run_check", out.get("accepted", False), json.dumps(out)[:300])
        return json.dumps({k: out.get(k) for k in ("accepted", "reason", "converged", "note",
                                                   "heavy_atoms", "dispersion_not_evaluated")})

    return [extract_card, audit_protocol, search_protocols, run_check]
