// Sidebar: the runs, newest first, grouped by day, like an executions list.
import { h, useState, SearchBox, tone, dayLabel } from "./api.js";

function RunRow({ item, current, onOpen }) {
  const meta = item.source === "recorded" ? "recorded" : item.private ? "private" : "";
  return h("li", null,
    h("button", { className: "run-row", "data-tone": tone(item.outcome), "aria-current": current, onClick: () => onOpen(item.id) },
      h("span", { className: "dot", "aria-hidden": "true" }),
      h("span", { className: "run-main" },
        h("strong", null, item.title || item.paper_id),
        h("span", null, item.outcome, meta ? ` · ${meta}` : "")),
      h("span", { className: "run-side" },
        h("span", null, item.seconds != null ? `${item.seconds}s` : "–"),
        h("span", null, item.paper_id))));
}

export function History({ runs, currentId, isNew, onOpen, onNew }) {
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [open, setOpen] = useState(false);
  const q = query.trim().toLowerCase();
  const outcomes = [...new Set(runs.map((r) => r.outcome))];
  const shown = runs.filter((r) => (!status || r.outcome === status) &&
    `${r.title} ${r.paper_id} ${r.outcome}`.toLowerCase().includes(q));
  const groups = [];
  for (const r of shown) {
    const day = dayLabel(r.created || 0);
    if (!groups.length || groups[groups.length - 1].day !== day) groups.push({ day, items: [] });
    groups[groups.length - 1].items.push(r);
  }
  const current = runs.find((r) => r.id === currentId);
  const pick = (fn) => (...args) => { setOpen(false); fn(...args); };
  return h("aside", { className: "history", "aria-label": "Run history" },
    h("div", { className: "history-head" }, h("h2", null, "Executions"),
      h("span", { className: "history-count" }, shown.length, " / ", runs.length)),
    h("button", { type: "button", className: "history-new", "aria-current": isNew, onClick: pick(onNew) },
      h("span", { "aria-hidden": "true" }, "+"), "New analysis"),
    h("button", { type: "button", className: "history-toggle", "aria-expanded": open, onClick: () => setOpen(!open) },
      h("span", null, "Executions"), h("span", { className: "current" }, current ? current.title : `${runs.length} runs`),
      h("i", { "aria-hidden": "true" })),
    h("div", { className: "history-body", "data-open": open },
      h("div", { className: "history-filters" },
        h(SearchBox, { value: query, onChange: setQuery, placeholder: "Search", label: "Search runs" }),
        h("select", { className: "field", value: status, "aria-label": "Filter by status", onChange: (e) => setStatus(e.target.value) },
          h("option", { value: "" }, "All statuses"), outcomes.map((o) => h("option", { key: o }, o)))),
      !shown.length && h("p", { className: "history-empty", role: "status" }, runs.length ? "No matching runs." : "No runs yet."),
      groups.map((g) => h("div", { key: g.day },
        h("p", { className: "history-day" }, g.day),
        h("ul", { className: "history-list" }, g.items.map((item) =>
          h(RunRow, { key: item.id, item, current: item.id === currentId, onOpen: pick(onOpen) })))))));
}
