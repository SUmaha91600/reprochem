"""What the Gradio page displays: the report list, the findings table, the cost line."""
from __future__ import annotations

import csv

from agentic.auditor import settings

LABELS = settings.ROOT / "agentic/auditor/eval/metal_labels.csv"


def metal_papers() -> list[tuple[str, str]]:
    """(label, paper id) for the corpus reports: metal-centred ones first."""
    titles = {}
    with open(settings.ROOT / "data/corpus_manifest.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            titles[r["paper_id"]] = r["title"]
    with LABELS.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    rows.sort(key=lambda r: (r["label"] != "1", r["paper_id"]))
    return [(f"{'[metal] ' if r['label'] == '1' else ''}{r['paper_id']} · {titles.get(r['paper_id'], '')[:70]}",
             r["paper_id"]) for r in rows]


def findings_table(res: dict) -> str:
    """The findings of every audited report, with the source of each rule."""
    lines = ["| Rule | Severity | Finding | Source |", "|---|---|---|---|"]
    for audit in res["memory"]["audits"].values():
        for f in audit["findings"]:
            lines.append(f"| {f['rule']} | {f['severity']} | {f['message']} | {f['source']['citation']} |")
        for w in audit["card_warnings"]:
            lines.append(f"| card | warning | {w} | extraction check |")
    return "\n".join(lines) if len(lines) > 2 else ""


def cost_line(res: dict) -> str:
    """Model, tokens, time and the list-price cost of the task."""
    s = res["summary"]
    prices = settings.config()["pricing"]
    model = (s["models_used"] or [res["primary_model"]])[0]
    p = prices.get(model, {"input": 0.0, "output": 0.0})
    usd = s["input_tokens"] / 1e6 * p["input"] + s["output_tokens"] / 1e6 * p["output"]
    # A private report runs on the local model by policy (S30): that is not a fallback after a failure.
    fb = (" · **local model: private report**" if res.get("private")
          else " · **fallback model**" if res["fallback_used"] else "")
    return (f"Model: {', '.join(s['models_used']) or 'none'}{fb} · {s['model_calls']} model calls · "
            f"{len([e for e in res['memory']['journal'] if e['step'] != 'verify'])} tool calls · "
            f"{s['input_tokens']} + {s['output_tokens']} tokens · {res['seconds']} s · "
            f"${usd:.5f} at list price ({prices['source']}, {prices['retrieved']}); free tier: $0")
