// The step panel: what one node did, and the evidence behind it.
import { h } from "./api.js";
import { KIND_LABEL } from "./graph.js";

export function CardFields({ card }) {
  const fields = Object.entries(card || {});
  return h("dl", { className: "card-grid" }, fields.map(([name, f]) =>
    h("div", { key: name, "data-found": f.value !== "NOT_FOUND", "data-unverified": f.verified === false || undefined },
      h("dt", null, name), h("dd", null, f.value))));
}

export function Findings({ findings }) {
  return h("ul", { className: "findings" }, findings.map((f, i) =>
    h("li", { key: f.rule + i, "data-severity": f.severity },
      h("code", null, f.rule), h("span", null, f.message || ""),
      f.source && h("small", null, `${f.severity} · ${f.source}`))));
}

function Quote({ head, id, text, note, consulted, tag }) {
  return h("div", { className: "evidence", "data-consulted": consulted || undefined },
    h("div", { className: "evidence-head" }, h("b", null, head), tag || h("span", null, id)),
    h("blockquote", null, "“", text, "”"), note && h("p", null, note));
}

// Bold, bullet lists and paragraphs of the agent's markdown answer, as elements (no HTML injection).
function Answer({ text }) {
  const inline = (s) => s.split(/(\*\*[^*]+\*\*)/).map((part, i) =>
    part.startsWith("**") ? h("strong", { key: i }, part.slice(2, -2)) : part);
  const blocks = [];
  for (const line of text.split("\n")) {
    const item = line.match(/^\s*[-*]\s+(.*)/);
    if (item) {
      const last = blocks[blocks.length - 1];
      if (last && last.type === "ul") last.items.push(item[1]); else blocks.push({ type: "ul", items: [item[1]] });
    } else if (line.trim()) blocks.push({ type: "p", text: line.trim() });
  }
  return h("div", { className: "answer" }, blocks.map((b, i) => b.type === "ul"
    ? h("ul", { key: i }, b.items.map((t, j) => h("li", { key: j }, inline(t))))
    : h("p", { key: i }, inline(b.text))));
}

function Body({ node, onDecide, busy }) {
  const d = node.data || {};
  switch (node.kind) {
    case "extract":
      return h("div", null, h("h3", null, "Method card"), h(CardFields, { card: d.card }),
        Object.entries(d.card || {}).filter(([, f]) => f.quote).length > 0 && h("h3", null, "Quotes from the report"),
        Object.entries(d.card || {}).filter(([, f]) => f.quote).map(([name, f]) =>
          h(Quote, { key: name, head: name, id: f.passage, text: f.quote,
            note: f.verified === false ? "The quote was not found in the passages: check it in the report." : "" })));
    case "audit":
      return h("div", null, h("h3", null, "Findings"), (d.findings || []).map((f, i) =>
        h(Quote, { key: i, head: `${f.rule} · ${f.severity || ""}`, id: "", text: f.evidence || f.message || f.rule,
          note: [f.message, f.fix_hint && `Fix: ${f.fix_hint}`, f.source && `Source: ${f.source}`].filter(Boolean).join(" · ") })));
    case "search":
      return h("div", null, h("h3", null, "Query"), h("p", { className: "panel-detail" }, d.query),
        (d.passages || []).length > 0 && h("h3", null, "Passages returned"),
        (d.passages || []).map((p) => h(Quote, { key: p.passage_id, head: p.title || p.paper_id, text: p.text,
          consulted: !p.cited, tag: h("span", { className: `cite-tag ${p.cited ? "cited" : "consulted"}` }, p.cited ? "cited" : "consulted"),
          note: p.passage_id })));
    case "citation":
      return h("ul", { className: "problems" }, (d.problems || []).map((p, i) => h("li", { key: i }, p)));
    case "approval": {
      const r = d.request || {};
      return h("div", null, Object.keys(r).length > 0 && h("dl", { className: "kv" },
        Object.entries(r).filter(([k, v]) => k !== "action" && v != null).map(([k, v]) => [h("dt", { key: k }, k), h("dd", { key: k + "v" }, String(v))])),
        d.approved == null && !node.record.startsWith("Inferred") && h("div", { className: "panel-actions" },
          h("button", { className: "button", disabled: busy, onClick: () => onDecide(false) }, "Refuse"),
          h("button", { className: "button primary", disabled: busy, onClick: () => onDecide(true) }, "Approve and run")));
    }
    case "warning":
    case "verified":
      return d.params && Object.keys(d.params).length ? h("dl", { className: "kv" },
        Object.entries(d.params).filter(([, v]) => v != null).map(([k, v]) => [h("dt", { key: k }, k), h("dd", { key: k + "v" }, String(v))])) : null;
    case "result":
      return h("div", null, h(Answer, { text: d.answer || "" }),
        (d.cited || []).length > 0 && h("p", { className: "panel-detail" }, "Cited passages: ", d.cited.join(", ")));
    default:
      return null;
  }
}

export function Panel({ graph, active, onSelect, onDecide, busy }) {
  if (!active) return h("aside", { className: "panel" });
  const i = graph.nodes.findIndex((n) => n.id === active.id);
  return h("aside", { className: "panel", "aria-label": "Selected step" },
    h("div", { className: "panel-bar" }, h("span", { "aria-live": "polite" }, `Step ${i + 1} of ${graph.nodes.length}`),
      h("div", null,
        h("button", { className: "button", disabled: i <= 0, onClick: () => onSelect(graph.nodes[i - 1].id) }, "Previous"),
        h("button", { className: "button", disabled: i >= graph.nodes.length - 1, onClick: () => onSelect(graph.nodes[i + 1].id) }, "Next"))),
    h("div", { className: "panel-body", "data-kind": active.kind },
      h("span", { className: "tag" }, KIND_LABEL[active.kind] || active.kind), h("span", { className: "record" }, active.record),
      h("h2", null, active.title),
      h("p", { className: "panel-detail" }, active.detail),
      h(Body, { node: active, onDecide, busy })));
}
