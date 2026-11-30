"""A static HTML report of one run: the graph of the steps the Auditor took, then each step with its evidence.

The graph follows the run, whatever path it took. The report has no script and
no external file, so it shows inside Gradio, as a downloaded file or in an e-mail.

    uv run python -m agentic.auditor.inspector.report --trace 4 -o run4.html   # a traced request
    from agentic.auditor.inspector.report import render, from_result           # a live Session.result()
"""
from __future__ import annotations

import argparse
import re
from html import escape
from pathlib import Path

from . import timeline
from .report_svg import COLORS, graph_svg

CSS = """
.rc{--line:#2b2b30;--muted:#8e8e96;--faint:#63636b;color:#ececef;background:#141416;font:14px/1.5 Inter,system-ui,sans-serif;
border:1px solid var(--line);border-radius:10px;padding:18px;max-width:1000px;margin:0 auto}
.rc *{box-sizing:border-box}.rc h1{margin:0 0 4px;font-size:18px;font-weight:600}.rc h2{margin:22px 0 8px;font-size:13px;font-weight:600}
.rc .meta{display:flex;flex-wrap:wrap;gap:4px 14px;margin:0 0 6px;font-size:12px;color:var(--faint)}
.rc .req{margin:8px 0 0;padding:8px 10px;border-left:2px solid #3a3a40;color:#c4c4cb;font-size:13px}
.rc .rc-graph{display:block;width:100%;height:auto;margin:14px 0 4px;background:#141416}
.rc .rc-t{fill:#ececef;font:600 12px Inter,system-ui,sans-serif;text-anchor:middle}
.rc .rc-c{fill:#8e8e96;font:11px Inter,system-ui,sans-serif;text-anchor:middle}
.rc a:hover rect{stroke:#ff6d5a}.rc ol.steps{list-style:none;margin:0;padding:0;border:1px solid var(--line);border-radius:10px}
.rc ol.steps>li+li{border-top:1px solid var(--line)}.rc .body ul{margin:0 0 8px;padding-left:18px}.rc details{padding:0}.rc ol.steps>li:target{background:#1d1d21}
.rc summary{display:grid;grid-template-columns:22px 10px minmax(0,1fr) auto;align-items:center;gap:8px;padding:9px 12px;cursor:pointer;list-style:none}
.rc summary::-webkit-details-marker{display:none}.rc .n{font:11px ui-monospace,monospace;color:var(--faint)}
.rc .dot{width:8px;height:8px;border-radius:50%}.rc .ttl b{font-weight:500}.rc .ttl span{margin-left:8px;color:var(--muted);font-size:12px}
.rc .rec{font:11px ui-monospace,monospace;color:var(--faint)}.rc .body{padding:0 12px 12px 52px;font-size:13px;color:#c4c4cb}
.rc .body p{margin:0 0 8px}.rc table{width:100%;border-collapse:collapse;font-size:12px;margin:4px 0 8px}
.rc td,.rc th{padding:5px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}.rc th{color:var(--faint);font-weight:500}
.rc .nf{color:#f0b44c}.rc blockquote{margin:6px 0;padding:6px 10px;border-left:2px solid #4cc38a;background:#1b1b1e;font:13px/1.45 Georgia,serif;color:#ececef}
.rc blockquote.consulted{border-left-color:#3a3a40;color:#c4c4cb}.rc .tag{font-size:10px;font-weight:600;text-transform:uppercase;letter-spacing:.04em}
.rc h1,.rc h2,.rc .ttl b,.rc .body b,.rc .body p,.rc .body li{color:#ececef!important}.rc h1{font-size:18px!important;line-height:1.3!important}.rc h2{font-size:13px!important}.rc .meta span{color:#8e8e96!important}.rc .req{color:#c4c4cb!important}.rc text{stroke:none!important;text-shadow:none!important;paint-order:normal!important}.rc ol.steps,.rc ol.steps>li{list-style:none!important;margin-left:0!important}
.rc .cited{color:#4cc38a}.rc .consulted-t{color:var(--muted)}.rc code{font:12px ui-monospace,monospace}
"""


def from_result(res: dict, pending: dict | None = None) -> dict:
    """A run record (the shape timeline.build reads) from Session.result(); pending: a check waiting for approval."""
    mem = res.get("memory", {})
    card = next(iter(mem.get("cards", {}).values()), None)
    audit = next(iter(mem.get("audits", {}).values()), None)
    stats = res.get("summary", {})
    return {"status": "needs_approval" if pending else "done", "pending": pending, "request": res.get("request", ""), "answer": res.get("answer", ""),
            "journal": mem.get("journal", []), "approvals": res.get("approvals", []), "refusals": mem.get("refusals", []),
            "memory": mem, "card": card, "audit": audit, "seconds": res.get("seconds"), "private": res.get("private"),
            "paper_id": (card or {}).get("paper_id") or (audit or {}).get("paper_id", ""),
            "stats": {"model_calls": stats.get("model_calls"), "tool_calls": stats.get("tool_calls"),
                      "tokens": (stats.get("input_tokens") or 0) + (stats.get("output_tokens") or 0),
                      "models": stats.get("models_used", [])}}


def _answer(text: str) -> str:
    """The answer's markdown as escaped paragraphs and lists (bold only)."""
    out, items = [], []
    for line in text.splitlines():
        safe = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(line.strip()))
        if re.match(r"^[-*]\s+", line.strip()):
            items.append(f"<li>{safe[2:]}</li>")
            continue
        if items:
            out.append(f"<ul>{''.join(items)}</ul>")
            items = []
        if safe:
            out.append(f"<p>{safe}</p>")
    if items:
        out.append(f"<ul>{''.join(items)}</ul>")
    return "".join(out)


def _evidence(n: dict) -> str:
    d, kind = n.get("data", {}), n["kind"]
    if kind == "extract" and d.get("card"):
        rows = "".join(f"<tr><td>{escape(k)}</td><td class=\"{'nf' if f['value'] == 'NOT_FOUND' else ''}\"><code>"
                       f"{escape(f['value'])}</code></td><td>{escape(f['quote'])}</td></tr>" for k, f in d["card"].items())
        return f"<table><tr><th>Setting</th><th>Value</th><th>Quote from the report</th></tr>{rows}</table>"
    if kind == "audit":
        return "".join(f"<p><code>{escape(f.get('rule', ''))}</code> {escape(f.get('severity', ''))} · "
                       f"{escape(f.get('message', ''))}</p>" + (f"<blockquote>{escape(f['evidence'])}</blockquote>" if f.get("evidence") else "")
                       + (f"<p>Fix: {escape(f['fix_hint'])} · Source: {escape(f.get('source', ''))}</p>" if f.get("fix_hint") else "")
                       for f in d.get("findings", []))
    if kind == "search":
        return "".join(f"<p><span class=\"tag {'cited' if p['cited'] else 'consulted-t'}\">{'cited' if p['cited'] else 'consulted'}"
                       f"</span> <code>{escape(p['passage_id'])}</code> {escape(p.get('title', '')[:90])}</p>"
                       f"<blockquote class=\"{'' if p['cited'] else 'consulted'}\">{escape(p.get('text', '')[:450])}</blockquote>"
                       for p in d.get("passages", []))
    if kind == "citation":
        return "<ul>" + "".join(f"<li>{escape(p)}</li>" for p in d.get("problems", [])) + "</ul>"
    params = d.get("params") or d.get("request") or {}
    if params:
        return "<table>" + "".join(f"<tr><td>{escape(str(k))}</td><td><code>{escape(str(v))}</code></td></tr>"
                                   for k, v in params.items() if v is not None and k != "action") + "</table>"
    if kind == "result":
        return _answer(d.get("answer", ""))
    return ""


def _step(i: int, n: dict) -> str:
    color = COLORS.get(n["kind"], "#8e8e96")
    return (f'<li id="rc-{n["id"]}"><details{" open" if n["kind"] == "result" else ""}><summary>'
            f'<span class="n">{i + 1:02d}</span><span class="dot" style="background:{color}"></span>'
            f'<span class="ttl"><b>{escape(n["title"])}</b><span>{escape(n["caption"])}</span></span>'
            f'<span class="rec">{escape(n["record"])}</span></summary>'
            f'<div class="body"><p>{escape(n["detail"])}</p>{_evidence(n)}</div></details></li>')


def render(rec: dict, title: str = "", page: bool = False) -> str:
    """The report of a run record; page=True wraps it in a complete HTML document."""
    # ── SAFEGUARD S38 · the run report escapes every text it shows (LLM05) ── tested by: test_report_escapes_text
    #    The answer, quotes and passages come from a model or a document; html.escape keeps them inert.
    graph = timeline.build(rec)
    s = rec.get("stats") or {}
    meta = [x for x in (rec.get("paper_id") and f"report {rec['paper_id']}", rec.get("seconds") and f"{rec['seconds']} s",
                        s.get("model_calls") is not None and f"{s['model_calls']} model calls",
                        s.get("tool_calls") is not None and f"{s['tool_calls']} tool calls",
                        s.get("tokens") and f"{s['tokens']:,} tokens", rec.get("private") and "private · local models") if x]
    body = (f'<div class="rc"><style>{CSS}</style><h1>{escape(title or rec.get("title") or "Auditor run")}</h1>'
            f'<p class="meta">{"".join(f"<span>{escape(m)}</span>" for m in meta)}</p>'
            + (f'<p class="req">{escape(rec["request"])}</p>' if rec.get("request") else "")
            + graph_svg(graph) + f'<h2>Steps · {len(graph["nodes"])}</h2><ol class="steps">'
            + "".join(_step(i, n) for i, n in enumerate(graph["nodes"])) + "</ol></div>")
    if not page:
        return body
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, '
            f'initial-scale=1"><title>{escape(title or "ReproChem run")}</title></head>'
            f'<body style="margin:0;padding:16px;background:#0f0f11">{body}</body></html>')


def main() -> None:
    ap = argparse.ArgumentParser(description="Write the HTML report of a traced request.")
    ap.add_argument("--trace", type=int, required=True, help="request number in agentic/results/traces_runs.json")
    ap.add_argument("-o", "--out", type=Path, required=True)
    args = ap.parse_args()
    from .store import RECORDED, load_recorded
    rec = next(r for r in load_recorded(RECORDED) if r["id"] == f"trace-{args.trace}")
    args.out.write_text(render(rec, page=True), encoding="utf-8")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
