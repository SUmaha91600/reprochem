// One run: automatic extract + audit, the optional follow-up form, then the live graph.
import { h, useEffect, useState, api, usePoll, LIVE, tone } from "./api.js";
import { RunGraph } from "./graph.js";
import { Panel, CardFields, Findings } from "./panel.js";

const INTENT = { fixes: "Cited fixes", check: "PySCF check" };
const STEPS = [["extract", "Extract method card", "Local student · Qwen3-1.7B + LoRA"],
  ["audit", "Audit protocol", "Sourced rules G1–G5, metal rules M1–M3"]];

function Header({ run }) {
  const s = run.stats || {};
  const intents = (run.actions || []).map((a) => INTENT[a]).concat(run.question ? ["Question"] : []);
  return h("header", { className: "run-head" }, h("div", null,
    h("div", { className: "run-meta" },
      h("span", { className: "status", "data-tone": tone(run.outcome) }, h("span", { className: "dot" }), run.outcome),
      run.paper_id && h("span", null, run.paper_id.startsWith("upload-") ? run.paper_id : `arXiv:${run.paper_id}`),
      run.private && h("span", null, "private · local models only"),
      run.source === "recorded" && h("span", null, "recorded trace"),
      (run.request || run.source === "recorded") && h("a", { className: "report-link", href: `/api/runs/${run.id}/report.html`,
        download: `reprochem-run-${run.id}.html` }, "Download report")),
    h("h1", null, run.title || run.paper_id),
    run.request && h("div", { className: "request-line" },
      h("span", { className: "intent auto", title: "Always runs, no prompt needed" }, "Extract + audit"),
      intents.map((t) => h("span", { key: t, className: "intent" }, t)),
      h("details", { className: "request-details" }, h("summary", null, "Request sent to the agent"), h("p", null, run.request))),
    h("ul", { className: "stats" },
      run.seconds != null && h("li", null, `${run.seconds} s`),
      s.model_calls != null && h("li", null, `${s.model_calls} model calls`),
      s.tool_calls != null && h("li", null, `${s.tool_calls} tool calls`),
      s.tokens != null && h("li", null, `${s.tokens.toLocaleString("en-US")} tokens`),
      s.models && s.models.length > 0 && h("li", null, s.models.join(", ")))));
}

function Pipeline({ run }) {
  const failed = run.status === "error";
  const state = (i) => {
    const done = (run.analysis || []).length;
    if (i < done) return "done";
    if (i === done) return failed ? "failed" : "running";
    return "waiting";
  };
  return h("ol", { className: "pipeline", "aria-label": "Automatic steps" }, STEPS.map(([key, title, text], i) =>
    h("li", { key, "data-state": state(i) }, h("span", { className: "pipe-icon", "aria-hidden": "true" }),
      h("span", { className: "pipe-text" }, h("strong", null, title), h("small", null, text)),
      h("span", { className: "pipe-state" }, { done: "Done", running: "Running", failed: "Failed", waiting: "Waiting" }[state(i)]))));
}

function NextSteps({ run, onStart, busy }) {
  const [actions, setActions] = useState({ fixes: false, check: false });
  const [question, setQuestion] = useState("");
  const chosen = Object.keys(actions).filter((k) => actions[k]);
  const toggle = (k) => setActions({ ...actions, [k]: !actions[k] });
  const option = (k, title, text) => h("label", { className: "action" },
    h("input", { type: "checkbox", checked: actions[k], onChange: () => toggle(k) }), h("strong", null, title), h("span", null, text));
  return h("section", { className: "block" },
    h("div", { className: "block-head" }, h("h2", null, "Next steps"), h("span", null, "optional · the agent takes over")),
    h("div", { className: "actions" },
      option("fixes", "Find cited fixes", "Search similar systems in the 120-paper corpus and cite a fix for each finding."),
      option("check", "Check a fixed protocol", "PySCF single point on a model system of at most 12 heavy atoms. You approve it first.")),
    h("form", { className: "ask", onSubmit: (e) => { e.preventDefault(); onStart(chosen, question); } },
      h("textarea", { rows: 2, value: question, maxLength: 600, placeholder: "Ask a question about this protocol (optional)…",
        onChange: (e) => setQuestion(e.target.value) }),
      h("div", { className: "ask-row" },
        h("span", { className: "ask-note" }, run.private ? "Private: the agent runs on the local model." :
          "The agent sees the card, the findings and corpus passages, never the full report."),
        h("button", { className: "button primary", disabled: busy || (!chosen.length && !question.trim()) }, "Start agent"))));
}

function ApprovalBar({ pending, onDecide, busy }) {
  const p = pending || {};
  const proto = [p.functional, p.basis, p.dispersion].filter(Boolean).join(" / ");
  return h("div", { className: "approval-bar", role: "alert" },
    h("p", null, "The agent asks to run a PySCF check of ", h("code", null, proto || "a protocol"), " on ",
      h("code", null, p.smiles || "a model system"), `, charge ${p.charge ?? "?"}, multiplicity ${p.multiplicity ?? "?"}.`),
    h("div", null, h("button", { className: "button", disabled: busy, onClick: () => onDecide(false) }, "Refuse"),
      h("button", { className: "button primary", disabled: busy, onClick: () => onDecide(true) }, "Approve and run")));
}

export function RunPage({ id, onChanged }) {
  const [view, setView] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [picked, setPicked] = useState(null);
  const load = () => api.run(id).then((v) => { setView(v); setError(""); }).catch((e) => setError(e.message));
  useEffect(() => { setView(null); setPicked(null); load(); }, [id]);
  const run = view?.run;
  usePoll(() => load().then(onChanged), 1000, Boolean(run && LIVE.has(run.status)));
  if (!view) return h("div", { className: "page" }, error ? h("p", { className: "error-note" }, error) : null);

  async function act(fn) {
    setBusy(true);
    try { setView(await fn()); setPicked(null); onChanged(); } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  const onStart = (actions, question) => act(() => api.followUp(id, actions, question));
  const onDecide = (approved) => act(() => api.approve(id, approved));
  const graph = view.graph;
  const followed = Boolean(run.request);
  const last = graph.nodes[graph.nodes.length - 1];
  const active = graph.nodes.find((n) => n.id === picked) || last;

  return h("div", null,
    h(Header, { run }),
    error && h("p", { className: "error-note", role: "alert" }, error),
    run.status === "error" && h("p", { className: "error-note" }, run.error || "The run failed."),
    !followed && h("div", { className: "narrow" },
      h(Pipeline, { run }),
      Object.keys(view.card).length > 0 && h("section", { className: "block" },
        h("div", { className: "block-head" }, h("h2", null, "Method card"),
          h("span", null, `${Object.values(view.card).filter((f) => f.value !== "NOT_FOUND").length} of 7 found`)),
        h(CardFields, { card: view.card })),
      run.audit && h("section", { className: "block" },
        h("div", { className: "block-head" }, h("h2", null, "Audit findings"), h("span", null, view.findings.length)),
        view.findings.length ? h(Findings, { findings: view.findings }) : h("p", { className: "ask-note" }, "No rule failed.")),
      run.status === "ready" && h(NextSteps, { run, onStart, busy })),
    followed && run.status === "needs_approval" && h(ApprovalBar, { pending: run.pending, onDecide, busy }),
    (followed || run.source === "recorded") && graph.nodes.length > 0 && h("div", { className: "board" },
      h(RunGraph, { graph, activeId: active?.id, onSelect: setPicked, pending: run.status === "needs_approval" }),
      h(Panel, { graph, active, onSelect: setPicked, onDecide, busy })));
}
