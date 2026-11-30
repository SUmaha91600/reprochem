"""The run inspector: one page and a small JSON API over the Auditor.

    uv run python -m agentic.auditor.inspector.server            # http://127.0.0.1:8770
    uv run python -m agentic.auditor.inspector.server --port 9000

GET  /api/papers                    corpus reports (metal-centred first)
GET  /api/runs                      run history, newest first
GET  /api/runs/<id>                 one run: record, method card, findings, graph
GET  /api/runs/<id>/report.html     the run as a static HTML report (graph and steps)
POST /api/analyses                  {paper_id | upload:{name, data_base64}, private} -> starts extract + audit
POST /api/runs/<id>/follow-up       {actions: ["fixes", "check"], question} -> starts the agent
POST /api/runs/<id>/approval        {approved: true | false} -> answers the pending PySCF check
"""
from __future__ import annotations

import argparse
import base64
import csv
import json
import mimetypes
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from agentic.auditor import settings

from . import report, timeline
from .jobs import Runner
from .store import Store

WEB = Path(__file__).with_name("web")
MAX_BODY = 15 * 1024 * 1024
RUN_PATH = re.compile(r"^/api/runs/([A-Za-z0-9-]{1,40})(?:/(follow-up|approval|report\.html))?$")


def papers() -> list[dict]:
    """Corpus reports with their title, whether a metal was labelled, and whether the file is here."""
    with open(settings.ROOT / "data/corpus_manifest.csv", encoding="utf-8") as fh:
        titles = {r["paper_id"]: r["title"] for r in csv.DictReader(fh)}
    with open(settings.ROOT / "agentic/auditor/eval/metal_labels.csv", encoding="utf-8") as fh:
        metal = {r["paper_id"]: r["label"] == "1" for r in csv.DictReader(fh)}
    md = settings.ROOT / settings.config()["corpus"]["md_dir"]
    out = [{"paper_id": pid, "title": t, "metal": metal.get(pid, False), "available": (md / f"{pid}.md").exists()}
           for pid, t in titles.items()]
    return sorted(out, key=lambda p: (not p["metal"], p["paper_id"]))


def run_view(rec: dict) -> dict:
    """What the page needs for one run."""
    return {"run": rec, "card": timeline.card_view(rec.get("card")),
            "findings": timeline.findings_view(rec.get("audit")), "graph": timeline.build(rec)}


class Handler(BaseHTTPRequestHandler):
    """Routes of the inspector; `runner` is set on the class by serve()."""

    runner: Runner

    def log_message(self, fmt, *args):            # one quiet line per API call
        if self.path.startswith("/api/") and not self.path.startswith("/api/runs/"):
            print(f"{self.command} {self.path}")

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json")

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("request too large")
        return json.loads(self.rfile.read(n) or b"{}")

    def _static(self, rel: str) -> None:
        # ── SAFEGUARD S37 · the inspector serves only its own folder, on the laptop only (LLM10) ── tested by: test_inspector.py
        #    Paths are resolved and must stay under web/; the server binds 127.0.0.1 (see serve()).
        path = (WEB / (rel or "index.html")).resolve()
        if WEB.resolve() not in path.parents or not path.is_file():
            return self._json({"error": "not found"}, 404)
        self._send(200, path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream")

    def do_GET(self):
        u = urlparse(self.path).path
        try:
            if u == "/api/papers":
                return self._json(papers())
            if u == "/api/runs":
                return self._json(self.runner.store.history())
            m = RUN_PATH.match(u)
            if m and m.group(2) == "report.html":
                rec = self.runner.view(m.group(1))
                if not rec:
                    return self._json({"error": "no such run"}, 404)
                return self._send(200, report.render(rec, page=True).encode(), "text/html; charset=utf-8")
            if m and not m.group(2):
                rec = self.runner.view(m.group(1))
                return self._json(run_view(rec)) if rec else self._json({"error": "no such run"}, 404)
            if u.startswith("/api/"):
                return self._json({"error": "unknown route"}, 404)
            return self._static(u.lstrip("/"))
        except Exception as err:                                           # noqa: BLE001
            return self._json({"error": f"{type(err).__name__}: {str(err)[:300]}"}, 500)

    def do_POST(self):
        u = urlparse(self.path).path
        try:
            body = self._body()
            if u == "/api/analyses":
                up = body.get("upload")
                upload = (up["name"], base64.b64decode(up["data_base64"])) if up else None
                run_id = self.runner.start_analysis(body.get("paper_id"), bool(body.get("private")), upload)
                return self._json({"id": run_id}, 201)
            m = RUN_PATH.match(u)
            if m and m.group(2) == "follow-up":
                self.runner.follow_up(m.group(1), list(body.get("actions") or []), str(body.get("question") or ""))
                return self._json(run_view(self.runner.view(m.group(1))))
            if m and m.group(2) == "approval":
                self.runner.decide(m.group(1), bool(body.get("approved")))
                return self._json(run_view(self.runner.view(m.group(1))))
            return self._json({"error": "unknown route"}, 404)
        except ValueError as err:
            return self._json({"error": str(err)}, 400)
        except Exception as err:                                           # noqa: BLE001
            return self._json({"error": f"{type(err).__name__}: {str(err)[:300]}"}, 500)


def serve(port: int, runner: Runner | None = None) -> ThreadingHTTPServer:
    """Build the server (bound to 127.0.0.1) without starting it."""
    Handler.runner = runner or Runner(Store())
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8770)
    args = ap.parse_args()
    httpd = serve(args.port)
    print(f"ReproChem run inspector on http://127.0.0.1:{args.port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
