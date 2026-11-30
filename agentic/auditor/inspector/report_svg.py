"""The run graph as a static SVG: a serpentine of nodes, each one a link to its step below.

No JavaScript, so the same markup works inside Gradio (gr.HTML runs no script),
in a downloaded file and in an e-mail. Every text goes through html.escape.
"""
from __future__ import annotations

from html import escape

DX, DY, TILE, TOP = 200, 150, 56, 18
COLORS = {"extract": "#a9bdfb", "audit": "#e1b1ef", "search": "#8fd3e8", "citation": "#f0b44c", "approval": "#f0b44c",
          "warning": "#f2727a", "policy": "#f2727a", "verified": "#4cc38a", "result": "#4cc38a", "running": "#ff6d5a"}
LINES = {"normal": "#6b6b74", "approval": "#f0b44c", "verified": "#4cc38a", "blocked": "#f2727a",
         "refused": "#f2727a", "retry": "#f0b44c", "live": "#ff6d5a"}
ICONS = {
    "extract": ["M7 3h7l4 4v14H7z", "M14 3v4h4", "M10 12h5M10 16h5"],
    "audit": ["M9 4h6v3H9z", "M7 5.5H5.5v15h13v-15H17", "M9 12l2 2 4-4", "M9 17h6"],
    "search": ["M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13z", "M15.5 15.5 20 20"],
    "citation": ["M12 8v5", "M12 16.5v.5", "M4 19 12 4l8 15z"],
    "approval": ["M9 6v12", "M15 6v12"],
    "warning": ["M12 7v6", "M12 16.5v.5", "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z"],
    "policy": ["M12 3 5 6v5c0 4.5 3 8 7 10 4-2 7-5.5 7-10V6z", "M9.5 9.5l5 5M14.5 9.5l-5 5"],
    "verified": ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M8 12.5l2.7 2.7L16 10"],
    "result": ["M5 4h14v16H5z", "M8 9h8M8 13h8M8 17h5"],
    "running": ["M12 3a9 9 0 1 0 9 9"],
}


def _place(i: int, cols: int) -> tuple[float, float, int, bool]:
    """Centre of node i's tile, its row, and whether the row runs left to right."""
    row, k = divmod(i, cols)
    ltr = row % 2 == 0
    col = k if ltr else cols - 1 - k
    return col * DX + DX / 2, row * DY + TOP + TILE / 2, row, ltr


def _edge(a: tuple, b: tuple, color: str, kind: str) -> str:
    (x1, y1, r1, ltr), (x2, y2, r2, _) = a, b
    half = TILE / 2
    if r1 == r2:
        sx, ex = (x1 + half, x2 - half) if ltr else (x1 - half, x2 + half)
        d = f"M{sx} {y1} H{ex}"
    else:                                   # down the side the row ended on, with rounded corners
        s = 1 if ltr else -1
        sx, o = x1 + s * half, 30
        d = (f"M{sx} {y1} H{sx + s * (o - 10)} Q{sx + s * o} {y1} {sx + s * o} {y1 + 10} V{y2 - 10} "
             f"Q{sx + s * o} {y2} {sx + s * (o - 10)} {y2} H{x2 + s * half}")
    dash = ' stroke-dasharray="5 6"' if kind == "refused" else ""
    return (f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.8"{dash} '
            f'marker-end="url(#rc-arrow-{kind})"/>')


def _node(n: dict, pos: tuple) -> str:
    x, y = pos[0], pos[1]
    color = COLORS.get(n["kind"], "#8e8e96")
    icon = "".join(f'<path d="{d}"/>' for d in ICONS.get(n["kind"], ICONS["result"]))
    fill = {"result": "#1d2e26", "warning": "#2a1c1e", "policy": "#2a1c1e"}.get(n["kind"], "#222226")
    stroke = {"result": "#2f5a46", "warning": "#5a2e33", "policy": "#5a2e33"}.get(n["kind"], "#3a3a40")
    title, caption = escape(n["title"]), escape(n["caption"][:30])
    return (f'<a href="#rc-{n["id"]}"><title>{title}: {caption}</title>'
            f'<rect x="{x - TILE / 2}" y="{y - TILE / 2}" width="{TILE}" height="{TILE}" rx="11" fill="{fill}" stroke="{stroke}"/>'
            f'<g transform="translate({x - 12} {y - 12})" fill="none" stroke="{color}" stroke-width="1.7" '
            f'stroke-linecap="round" stroke-linejoin="round">{icon}</g>'
            f'<text x="{x}" y="{y + TILE / 2 + 18}" class="rc-t">{title}</text>'
            f'<text x="{x}" y="{y + TILE / 2 + 34}" class="rc-c">{caption}</text></a>')


def graph_svg(graph: dict, cols: int = 4) -> str:
    """The SVG of a run graph (nodes and edges from timeline.build)."""
    nodes = graph["nodes"]
    if not nodes:
        return ""
    cols = min(cols, len(nodes))
    pos = {n["id"]: _place(i, cols) for i, n in enumerate(nodes)}
    rows = (len(nodes) - 1) // cols + 1
    width, height = cols * DX + 40, rows * DY + 10
    markers = "".join(f'<marker id="rc-arrow-{k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                      f'orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{c}"/></marker>'
                      for k, c in LINES.items())
    edges = "".join(_edge(pos[e["source"]], pos[e["target"]], LINES.get(e["kind"], LINES["normal"]), e["kind"])
                    for e in graph["edges"])
    body = "".join(_node(n, pos[n["id"]]) for n in nodes)
    return (f'<svg class="rc-graph" viewBox="-20 0 {width} {height}" role="img" aria-label="Run graph, '
            f'{len(nodes)} steps"><defs>{markers}</defs>{edges}{body}</svg>')
