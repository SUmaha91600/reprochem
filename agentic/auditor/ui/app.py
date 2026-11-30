"""S10: Gradio interface on the Auditor, with the approval step and the cost of each task.

    uv run python -m agentic.auditor.ui.app        # http://127.0.0.1:7860, local only

Pick a corpus report or upload one (pdf, docx, xlsx, csv, ipynb, md, txt), write the
request, press Audit. If the agent asks to run a PySCF check, the request is shown with
Approve / Refuse buttons. A report ticked "private" is read by the local models only.
"""
from __future__ import annotations

import hashlib
import tempfile

import gradio as gr

from agentic.auditor.inspector.report import from_result, render
from agentic.auditor.session import Session
from agentic.auditor.ui.views import cost_line, findings_table, metal_papers

DEFAULT_REQUEST = "Audit the protocol of this report and propose cited fixes for every finding."


def _upload(path: str) -> tuple[str, str]:
    """Convert an uploaded file to markdown and give it an upload id the policy accepts."""
    from app.ingest import to_markdown
    text = to_markdown(path)
    return "upload-" + hashlib.sha256(text.encode()).hexdigest()[:8], text


def start(paper: str, upload: str | None, private: bool, request: str):
    """Start a request; returns the answer, or the approval request, and the session."""
    docs, internal, target = {}, set(), paper
    if upload:
        target, text = _upload(upload)
        docs[target] = text
        if private:
            internal.add(target)
    full = f"{request.strip() or DEFAULT_REQUEST} Report: {target}."
    s = Session(full, docs=docs, internal=internal, tags=["ui"])
    return _show(s, s.start())


def decide(s: Session | None, approved: bool):
    """Pass the reviewer's decision to the paused request."""
    if s is None:
        return "No request waiting.", "", "", gr.update(visible=False), None, "", None
    return _show(s, s.resume(approved))


def approve(s: Session | None):
    """The reviewer approves the pending check."""
    return decide(s, True)


def refuse(s: Session | None):
    """The reviewer refuses the pending check."""
    return decide(s, False)


def _show(s: Session, step: dict):
    """What the page shows after a step."""
    if step["status"] == "needs_approval":
        a = step["approval"]
        text = (f"**The agent asks to run a PySCF check.** {a['functional']} / {a['basis']}"
                f"{' + ' + a['dispersion'] if a.get('dispersion') else ''}, charge {a['charge']}, "
                f"multiplicity {a['multiplicity']}, model system `{a['smiles']}`. Approve?")
        return text, "", "", gr.update(visible=True), s, render(from_result(s.result(), pending=a), "Run so far"), None
    res = s.result()
    return (res["answer"], findings_table(res), cost_line(res), gr.update(visible=False), None,
            render(from_result(res), "Steps of this run"), _report_file(res))


def _report_file(res: dict) -> str | None:
    """The run's HTML report as a file to download; none for a private report (it would hold its quotes)."""
    if res.get("private"):
        return None
    with tempfile.NamedTemporaryFile("w", suffix=".html", prefix="reprochem-run-", delete=False, encoding="utf-8") as fh:
        fh.write(render(from_result(res), "ReproChem run", page=True))
    return fh.name


def build() -> gr.Blocks:
    """The page: inputs, answer, findings, cost and latency, approval buttons."""
    with gr.Blocks(title="ReproChem Auditor") as demo:
        gr.Markdown("# ReproChem Auditor\nAudits the computational protocol of a chemistry report.")
        with gr.Row():
            paper = gr.Dropdown(metal_papers(), value="2311.01704", label="Corpus report")
            upload = gr.File(label="or upload a report", type="filepath")
            private = gr.Checkbox(label="private report (local models only)", value=False)
        request = gr.Textbox(DEFAULT_REQUEST, label="Request", lines=2)
        go = gr.Button("Audit", variant="primary")
        with gr.Group(visible=False) as approval:
            with gr.Row():
                yes = gr.Button("Approve the check")
                no = gr.Button("Refuse")
        answer = gr.Markdown()
        table = gr.Markdown()
        cost = gr.Markdown()
        steps = gr.HTML()                                   # the graph of the steps, rebuilt for each run
        report = gr.File(label="Run report (HTML)", interactive=False)
        state = gr.State(None)
        outs = [answer, table, cost, approval, state, steps, report]
        go.click(start, [paper, upload, private, request], outs, api_name="start")
        yes.click(approve, [state], outs, api_name="approve")
        no.click(refuse, [state], outs, api_name="refuse")
    return demo


if __name__ == "__main__":
    # ── SAFEGUARD S33 · the interface listens on the laptop only (LLM10) ── tested by: launch checklist
    #    Bound to 127.0.0.1 and never shared: a report uploaded here does not leave the machine through Gradio.
    build().launch(server_name="127.0.0.1", server_port=7860, share=False)
