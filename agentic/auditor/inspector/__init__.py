"""Run inspector: start an analysis from a report, follow the agent, check each step's evidence.

server.py   the page and its JSON API (127.0.0.1 only)
jobs.py     automatic extract + audit, then the optional agent follow-up with approvals
store.py    run records: public runs on disk (data/inspector/), private ones in memory
timeline.py a run record -> the nodes and edges of the graph
web/        the page (React and React Flow, bundled in web/vendor.js; no build step)
"""
