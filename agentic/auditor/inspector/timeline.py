"""Turn a run record into the nodes and edges the run inspector draws.

The order comes from the journal (one line per tool call that ran, plus verify).
Approvals and policy refusals are not journal lines: each carries `after`, the
journal length when it happened, and is placed right after that line. Details
come from the run's memory: the k-th search line is the k-th search, and so on.
"""
from __future__ import annotations

import json
import re

from agentic.auditor.graph import CITATION

FIELDS = ("functional", "basis", "dispersion", "solvation", "charge", "multiplicity", "software")
REVIEWER_REFUSED = "refused by the reviewer"


def _node(kind: str, title: str, caption: str, detail: str, record: str, **data) -> dict:
    record = "Automatic step" if record == "Journal #0" else record
    return {"kind": kind, "title": title, "caption": caption, "detail": detail, "record": record, "data": data}


def card_view(card: dict | None) -> dict:
    """value, quote and verified flag of each of the 7 settings."""
    if not card:
        return {}
    out = {}
    for name in FIELDS:
        f = card.get(name) or {}
        cit = f.get("citation") or {}
        out[name] = {"value": f.get("value", "NOT_FOUND"), "quote": cit.get("quote", ""),
                     "passage": cit.get("chunk_id", ""), "verified": cit.get("verified")}
    return out


def findings_view(audit: dict | None) -> list[dict]:
    """Findings with their evidence and the source of the rule."""
    return [{"rule": f["rule"], "severity": f["severity"], "message": f["message"], "evidence": f["evidence"],
             "fix_hint": f["fix_hint"], "source": f["source"]["citation"]} for f in (audit or {}).get("findings", [])]


def _missing(detail: str) -> list[str]:
    m = re.search(r"missing (\[.*\])", detail)
    return json.loads(m.group(1).replace("'", '"')) if m else []


def _extract(e: dict, rec: dict) -> dict:
    missing = _missing(e["detail"])
    cap = "all 7 found" if not missing else f"{len(missing)} setting{'s' * (len(missing) > 1)} missing"
    return _node("extract", "Extract method card", cap if e["ok"] else "failed",
                 f"The local student read the report. Missing: {', '.join(missing) or 'none'}." if e["ok"] else e["detail"],
                 f"Journal #{e['n']}", card=card_view(rec.get("card")), missing=missing)


def _audit(e: dict, rec: dict) -> dict:
    rules = re.findall(r"'([GM]\d)'", e["detail"])
    findings = findings_view(rec.get("audit")) or [{"rule": r} for r in rules]
    return _node("audit", "Audit protocol", " · ".join(rules) or "no finding",
                 f"{len(rules)} sourced rule{'s' * (len(rules) != 1)} failed." if e["ok"] else e["detail"],
                 f"Journal #{e['n']}", findings=findings)


def _search(e: dict, search: dict | None, cited: set[str]) -> dict:
    passages = [{**p, "cited": p["passage_id"] in cited} for p in (search or {}).get("passages", [])]
    query = (search or {}).get("query") or e["detail"].split(" -> ")[0].strip("'")
    m = re.search(r"-> (\d+) passages", e["detail"])
    count = len(passages) if search else int(m.group(1)) if m else 0
    return _node("search", "Search corpus", f"{count} passage{'s' * (count != 1)}" if e["ok"] else "failed",
                 (search or {}).get("note") or f"Query: {query}", f"Journal #{e['n']}", query=query, passages=passages)


def _check(e: dict, check: dict | None) -> dict:
    result = (check or {}).get("result") or {}
    if not result and e["detail"].startswith("{"):
        try:
            result = json.loads(e["detail"])
        except json.JSONDecodeError:
            result = {}
    params = (check or {}).get("params") or {}
    ok = bool(result.get("accepted"))
    reason = result.get("reason") or result.get("note") or ""
    tried = params.get("functional") or (reason.rsplit(": ", 1)[-1][:24] if reason else "")
    return _node("verified" if ok else "warning", "Check passed" if ok else "Check rejected", tried,
                 reason or ("PySCF converged." if result.get("converged") else e["detail"][:300]),
                 f"Journal #{e['n']}", params=params, result=result)


def _verify(e: dict) -> dict:
    if e["ok"]:
        return _node("verified", "Citations checked", "accepted", "Every cited passage was returned by a search.",
                     f"Journal #{e['n']}")
    problems = list(dict.fromkeys(p.strip() for p in e["detail"].split(";") if p.strip()))
    return _node("citation", "Sent back to the agent", f"{len(problems)} problem{'s' * (len(problems) > 1)}",
                 "The verifier found problems and asked the agent to fix them.", f"Journal #{e['n']}",
                 problems=problems)


def _approval(a: dict, inferred: bool = False) -> dict:
    req = a.get("request") or {}
    label = "approved" if a.get("approved") else "refused" if a.get("approved") is False else "waiting"
    proto = " / ".join(x for x in (req.get("functional"), req.get("basis"), req.get("dispersion")) if x)
    what = "a PySCF check" + (f" of {proto} on the model system {req.get('smiles')}" if proto else "")
    detail = ("Inferred from the journal: a check ran, so it was approved." if inferred else
              f"The agent asks to run {what}. Waiting for the reviewer." if label == "waiting" else
              f"The reviewer {label} {what}.")
    caption = f"{label} (inferred)" if inferred else f"{req.get('functional', '')} · {label}".strip(" ·")
    return _node("approval", "Approval", caption, detail,
                 "Inferred" if inferred else "Approval", request=req, approved=a.get("approved"))


def _refusal(r: dict) -> dict:
    return _node("policy", "Refused by policy", r["tool"], r["reason"], "Policy")


def build(rec: dict) -> dict:
    """Nodes (with ids) and edges for a run record (live or recorded)."""
    mem = rec.get("memory") or {}
    journal = rec.get("journal") or mem.get("journal") or []
    answer = rec.get("answer") or ""
    cited = set(CITATION.findall(answer))
    searches, checks = list(mem.get("searches", [])), list(mem.get("checks", []))
    approvals = rec.get("approvals")
    analysis = rec.get("analysis") or []
    keyed: list[tuple[tuple, dict]] = []
    seen_extract = bool(analysis)
    for e in [{**a, "n": 0, "pos": i} for i, a in enumerate(analysis)] + journal:
        key, step = ((0, e["pos"]) if "pos" in e else (e["n"], 0)), e["step"]
        if step == "extract_card":
            if seen_extract and "already extracted" in e["detail"]:
                continue
            node = _extract(e, rec)
        elif step == "audit_protocol":
            node = _audit(e, rec)
        elif step == "search_protocols":
            node = _search(e, searches.pop(0) if e["ok"] and searches else None, cited)
        elif step == "run_check":
            check = checks.pop(0) if checks else None
            if REVIEWER_REFUSED in e["detail"]:
                continue                                   # the approval node already shows the refusal
            if approvals is None:                          # recorded run: approvals were not saved
                keyed.append(((e["n"], -1), _approval({"approved": True}, inferred=True)))
            node = _check(e, check)
        elif step == "verify":
            node = _verify(e)
        else:
            node = _node("search", step, "", e["detail"], f"Journal #{e['n']}")
        keyed.append((key, node))
    # Between two journal lines, approvals and refusals keep the order they happened in (`at`).
    for i, a in enumerate(approvals or []):
        keyed.append(((a.get("after", 0), 1, a.get("at", 0), i), _approval(a)))
    for i, r in enumerate(rec.get("refusals") or mem.get("refusals") or []):
        keyed.append(((r.get("after", 0), 1, r.get("at", 0), i), _refusal(r)))
    nodes = [n for _, n in sorted(keyed, key=lambda kn: kn[0])]
    nodes += _tail(rec, cited)
    for i, n in enumerate(nodes):
        n["id"] = f"s{i}"
    return {"nodes": nodes, "edges": _edges(nodes)}


def _tail(rec: dict, cited: set[str]) -> list[dict]:
    """The node that ends the run so far: the answer, a pending approval or a running step."""
    status = rec.get("status")
    if status == "needs_approval":
        return [_approval({"request": rec.get("pending"), "approved": None})]
    if status in ("extracting", "auditing", "running"):
        return [_node("running", "Running", rec.get("running_label", "agent"), "The run is still going.", "Live")]
    if rec.get("answer"):
        failed = rec["answer"].startswith("ERROR")
        caption = "error" if failed else f"{len(cited)} passage{'s' * (len(cited) != 1)} cited" if cited else "ready"
        return [_node("warning" if failed else "result", "Answer", caption, rec["answer"][:300] if failed else
                      "The agent's final answer.", "Answer", answer=rec["answer"], cited=sorted(cited))]
    return []


def _edges(nodes: list[dict]) -> list[dict]:
    """One edge between consecutive nodes, typed by what the second node is."""
    out = []
    for a, b in zip(nodes, nodes[1:]):
        kind = ("blocked" if b["kind"] == "warning" else "approval" if b["kind"] == "approval" else
                "refused" if b["kind"] == "policy" else "retry" if a["kind"] == "citation" else
                "live" if b["kind"] == "running" else "verified" if b["kind"] in ("result", "verified") else "normal")
        out.append({"source": a["id"], "target": b["id"], "kind": kind})
    return out
