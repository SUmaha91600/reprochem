// New analysis: add a report (upload or corpus) and the extraction and audit start at once.
import { h, useEffect, useState, api, SearchBox, fileToBase64 } from "./api.js";

const METAL = /\b(Fe|Ru|Ir|Os|Rh|Pd|Pt|Cu|Co|Ni|Mn|Cr|Zn|Ti|V|Mo|W|Re|Au|Ag)\b/;

export function StartPage({ onStarted }) {
  const [papers, setPapers] = useState([]);
  const [query, setQuery] = useState("");
  const [priv, setPriv] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [over, setOver] = useState(false);
  useEffect(() => { api.papers().then(setPapers).catch((e) => setError(e.message)); }, []);

  async function start(body) {
    setBusy(true); setError("");
    try { onStarted((await api.analyse({ ...body, private: priv })).id); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  async function upload(file) {
    if (!file) return;
    start({ upload: { name: file.name, data_base64: await fileToBase64(file) } });
  }
  const q = query.trim().toLowerCase();
  const shown = papers.filter((p) => `${p.paper_id} ${p.title}`.toLowerCase().includes(q)).slice(0, 60);
  const available = papers.filter((p) => p.available).length;

  return h("div", { className: "page" },
    h("header", { className: "page-head" }, h("h1", null, "New analysis"),
      h("p", null, "Add a report. Extraction and audit start right away: no prompt needed.")),
    h("label", { className: "dropzone", "data-over": over || undefined,
      onDragOver: (e) => { e.preventDefault(); setOver(true); }, onDragLeave: () => setOver(false),
      onDrop: (e) => { e.preventDefault(); setOver(false); upload(e.dataTransfer.files[0]); } },
      h("input", { type: "file", disabled: busy, accept: ".pdf,.md,.txt,.docx,.xlsx,.xlsm,.csv,.ipynb",
        onChange: (e) => upload(e.target.files[0]) }),
      h("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, h("path", { d: "M12 16V4m0 0-4.5 4.5M12 4l4.5 4.5M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3" })),
      h("strong", null, busy ? "Starting…" : "Drop a report or browse"),
      h("span", null, "PDF, DOCX, XLSX, CSV, notebook or Markdown · at most 10 MB")),
    error && h("p", { className: "error-note", role: "alert" }, error),
    h("label", { className: "toggle" },
      h("input", { type: "checkbox", checked: priv, onChange: (e) => setPriv(e.target.checked) }),
      h("span", { className: "switch", "aria-hidden": "true" }),
      h("span", null, h("strong", null, "Private report"),
        h("small", null, "Local models only, no cloud trace, and the run is not saved to disk."))),
    h("div", { className: "paper-tools" },
      h("p", { className: "section-label" }, `Or start from a corpus report · ${available} of ${papers.length} downloaded`),
      h(SearchBox, { value: query, onChange: setQuery, placeholder: "Search the corpus", label: "Search corpus reports" })),
    h("ul", { className: "paper-list" }, shown.map((p) => {
      const metal = (p.title.match(METAL) || [])[1] || (p.metal ? "M" : "");
      return h("li", { key: p.paper_id },
        h("button", { className: "paper-row", disabled: busy || !p.available, onClick: () => start({ paper_id: p.paper_id }),
          title: p.available ? "" : "Not downloaded: run scripts/fetch_corpus.py" },
          h("span", { className: "paper-tag", "aria-hidden": "true" }, metal || "—"),
          h("span", { className: "paper-main" }, h("strong", null, p.title), h("span", null, `arXiv:${p.paper_id}`)),
          h("span", { className: "paper-go", "aria-hidden": "true" }, p.available ? "→" : "missing")));
    })));
}
