// The run as a graph: one node per step, laid out in a serpentine (rows alternate direction).
import { h, useEffect, useMemo, useRef, useState, ReactFlow, Background, BackgroundVariant, Controls, Handle,
  Position, MarkerType } from "./api.js";

const ICONS = {
  extract: ["M7 3h7l4 4v14H7z", "M14 3v4h4", "M10 12h5M10 16h5"],
  audit: ["M9 4h6v3H9z", "M7 5.5H5.5v15h13v-15H17", "M9 12l2 2 4-4", "M9 17h6"],
  search: ["M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13z", "M15.5 15.5 20 20"],
  citation: ["M12 8v5", "M12 16.5v.5", "M4 19 12 4l8 15z"],
  approval: ["M9 6v12", "M15 6v12"],
  warning: ["M12 7v6", "M12 16.5v.5", "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z"],
  policy: ["M12 3 5 6v5c0 4.5 3 8 7 10 4-2 7-5.5 7-10V6z", "M9.5 9.5l5 5M14.5 9.5l-5 5"],
  verified: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M8 12.5l2.7 2.7L16 10"],
  result: ["M5 4h14v16H5z", "M8 9h8M8 13h8M8 17h5"],
  running: ["M12 3a9 9 0 1 0 9 9"],
};
export const LINES = { normal: "#6b6b74", approval: "#f0b44c", verified: "#4cc38a", blocked: "#f2727a",
  refused: "#f2727a", retry: "#f0b44c", live: "#ff6d5a" };
const LEGEND = { approval: "Approval", blocked: "Rejected check", refused: "Refused by policy", retry: "Sent back" };
export const KIND_LABEL = { extract: "Extraction", audit: "Audit rules", search: "Corpus search", citation: "Citation check",
  approval: "Approval", warning: "Rejected", policy: "Policy", verified: "Verified", result: "Answer", running: "Running" };

function Icon({ kind }) {
  return h("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, (ICONS[kind] || ICONS.result).map((d) => h("path", { key: d, d })));
}

function StepNode({ data }) {
  return h("div", { className: "node", "data-kind": data.kind, "data-pending": data.pending || undefined },
    data.ports.map((p) => {
      const [dir, side] = p.split("-");
      return h(Handle, { key: p, id: p, type: dir === "in" ? "target" : "source", isConnectable: false,
        position: side === "left" ? Position.Left : Position.Right });
    }),
    h("div", { className: "node-tile" }, h(Icon, { kind: data.kind })),
    h("strong", null, data.title), h("small", null, data.caption));
}
const nodeTypes = { step: StepNode };

// Position and handle sides of node i in a serpentine of `cols` columns.
function place(i, cols, dx, dy) {
  const row = Math.floor(i / cols), k = i % cols, ltr = row % 2 === 0;
  return { x: (ltr ? k : cols - 1 - k) * dx, y: row * dy, row, ltr };
}
function sides(a, b) {
  if (a.row === b.row) return a.ltr ? ["right", "left"] : ["left", "right"];
  return a.ltr ? ["right", "right"] : ["left", "left"];
}

function useCompact() {
  const query = "(max-width: 660px)";
  const [compact, setCompact] = useState(() => matchMedia(query).matches);
  useEffect(() => {
    const m = matchMedia(query), f = () => setCompact(m.matches);
    m.addEventListener("change", f);
    return () => m.removeEventListener("change", f);
  }, []);
  return compact;
}

export function RunGraph({ graph, activeId, onSelect, pending }) {
  const compact = useCompact();
  const flow = useRef(null);
  const cols = compact ? 2 : 4;
  const { nodes, edges } = useMemo(() => {
    const pos = graph.nodes.map((_, i) => place(i, cols, compact ? 200 : 224, compact ? 150 : 170));
    const index = Object.fromEntries(graph.nodes.map((n, i) => [n.id, i]));
    const ports = graph.nodes.map(() => new Set());
    const edges = graph.edges.map((e) => {
      const a = pos[index[e.source]], b = pos[index[e.target]];
      const [from, to] = sides(a, b);
      ports[index[e.source]].add(`out-${from}`);
      ports[index[e.target]].add(`in-${to}`);
      const color = LINES[e.kind] || LINES.normal;
      return { id: `${e.source}-${e.target}`, source: e.source, target: e.target, sourceHandle: `out-${from}`,
        targetHandle: `in-${to}`, type: from === to ? "smoothstep" : "default", animated: e.kind === "live",
        pathOptions: from === to ? { offset: compact ? 40 : 52, borderRadius: 16 } : { curvature: 0.3 },
        markerEnd: { type: MarkerType.ArrowClosed, color, width: 11, height: 11 },
        style: { stroke: color, strokeWidth: 1.8, strokeDasharray: e.kind === "refused" ? "5 6" : undefined },
        selectable: false, focusable: false };
    });
    const nodes = graph.nodes.map((n, i) => ({
      id: n.id, type: "step", position: { x: pos[i].x, y: pos[i].y }, selected: n.id === activeId,
      data: { ...n, ports: [...ports[i]], pending: pending && i === graph.nodes.length - 1 && n.kind === "approval" },
      ariaRole: "button", ariaLabel: `${n.title}, ${n.caption}` }));
    return { nodes, edges };
  }, [graph, cols, compact, activeId, pending]);
  const count = graph.nodes.length;
  useEffect(() => { requestAnimationFrame(() => flow.current?.fitView({ padding: 0.12, maxZoom: 1.1, duration: 200 })); }, [count, cols]);
  const kinds = new Set(graph.edges.map((e) => e.kind));
  return h("section", { className: "graph", "aria-label": "Run graph" },
    h(ReactFlow, { nodes, edges, nodeTypes, onInit: (i) => { flow.current = i; }, fitView: true,
      fitViewOptions: { padding: 0.12, maxZoom: 1.1 }, minZoom: 0.3, maxZoom: 1.7, nodesConnectable: false,
      nodesDraggable: false, edgesFocusable: false, deleteKeyCode: null, zoomOnScroll: false, zoomOnDoubleClick: false,
      onNodeClick: (_, n) => onSelect(n.id), proOptions: { hideAttribution: true } },
      h(Background, { variant: BackgroundVariant.Dots, gap: 20, size: 1, color: "#333336" }),
      h(Controls, { showInteractive: false })),
    h("div", { className: "legend", "aria-label": "Legend" },
      h("span", null, h("i", { style: { "--c": LINES.normal } }), "Run path"),
      Object.entries(LEGEND).filter(([k]) => kinds.has(k)).map(([k, label]) =>
        h("span", { key: k }, h("i", { className: k === "refused" ? "dash" : "", style: { "--c": LINES[k] } }), label))));
}
