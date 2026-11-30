// Root: top bar, history sidebar, and the page chosen by the URL hash (#/new or #/runs/<id>).
import { React, h, useEffect, useState, createRoot, api, usePoll } from "./api.js";
import { History } from "./history.js";
import { StartPage } from "./start.js";
import { RunPage } from "./run.js";

function route() {
  const m = location.hash.match(/^#\/runs\/([A-Za-z0-9-]+)/);
  return m ? { page: "run", id: m[1] } : { page: "new" };
}

function App() {
  const [where, setWhere] = useState(route);
  const [runs, setRuns] = useState([]);
  const [offline, setOffline] = useState(false);
  const refresh = () => api.runs().then((r) => { setRuns(r); setOffline(false); }).catch(() => setOffline(true));
  useEffect(() => {
    refresh();
    const onHash = () => setWhere(route());
    addEventListener("hashchange", onHash);
    return () => removeEventListener("hashchange", onHash);
  }, []);
  const anyLive = runs.some((r) => ["Running"].includes(r.outcome));
  usePoll(refresh, 2000, anyLive);
  const open = (id) => { location.hash = `#/runs/${id}`; };
  return h(React.Fragment, null,
    h("header", { className: "topbar" },
      h("a", { className: "brand", href: "#/new" }, h("span", { className: "brand-mark", "aria-hidden": "true" },
        h("i"), h("i"), h("i")), "ReproChem"),
      h("span", { className: "top-title" }, "Run inspector"),
      h("span", { className: "top-status", "data-off": offline || undefined }, offline ? "Server unreachable" : "Local server")),
    h("div", { className: "workspace" },
      h(History, { runs, currentId: where.id, isNew: where.page === "new", onOpen: open, onNew: () => { location.hash = "#/new"; } }),
      h("main", null, where.page === "run"
        ? h(RunPage, { key: where.id, id: where.id, onChanged: refresh })
        : h(StartPage, { onStarted: (id) => { refresh(); open(id); } }))));
}

createRoot(document.getElementById("root")).render(h(App));
