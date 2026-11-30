// JSON API of agentic/auditor/inspector/server.py, and helpers shared by the views.
export const { React, createRoot, ReactFlow, Background, BackgroundVariant, Controls, Handle, Position, MarkerType } =
  globalThis.ReproChemFlow;
export const { useEffect, useMemo, useRef, useState, useCallback } = React;
export const h = React.createElement;

async function call(method, path, body) {
  const res = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export const api = {
  papers: () => call("GET", "/api/papers"),
  runs: () => call("GET", "/api/runs"),
  run: (id) => call("GET", `/api/runs/${encodeURIComponent(id)}`),
  analyse: (body) => call("POST", "/api/analyses", body),
  followUp: (id, actions, question) => call("POST", `/api/runs/${encodeURIComponent(id)}/follow-up`, { actions, question }),
  approve: (id, approved) => call("POST", `/api/runs/${encodeURIComponent(id)}/approval`, { approved }),
};

export const LIVE = new Set(["extracting", "auditing", "running"]);

// Colour of a run's status dot, from its outcome label (store.outcome on the server).
export function tone(outcome) {
  if (!outcome) return "info";
  if (outcome === "Running") return "live";
  if (outcome === "Waiting for approval" || outcome === "Checks rejected") return "warn";
  if (outcome === "Failed" || outcome === "Stopped by policy") return "err";
  if (outcome === "Answered") return "ok";
  return "info";
}

export function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

export function dayLabel(seconds) {
  const d = new Date(seconds * 1000);
  const today = new Date();
  if (d.toDateString() === today.toDateString()) return "Today";
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function SearchBox({ value, onChange, placeholder, label }) {
  return h("label", { className: "search-box" },
    h("svg", { viewBox: "0 0 16 16", "aria-hidden": "true" }, h("circle", { cx: 7, cy: 7, r: 4.5 }), h("path", { d: "M10.5 10.5 14 14" })),
    h("input", { className: "field", type: "search", value, placeholder, "aria-label": label,
      onChange: (e) => onChange(e.target.value) }));
}

// Poll fn every `ms` while `active` is true; fn may return a promise.
export function usePoll(fn, ms, active) {
  const saved = useRef(fn);
  saved.current = fn;
  useEffect(() => {
    if (!active) return undefined;
    const t = setInterval(() => saved.current(), ms);
    return () => clearInterval(t);
  }, [ms, active]);
}
