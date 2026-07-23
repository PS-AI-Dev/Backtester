import { useEffect, useMemo, useRef, useState } from "react";

import { api } from "./api";
import TabBar from "./components/TabBar";
import Workspace from "./components/Workspace";
import { loadPersistedTabs, newTab, savePersistedTabs } from "./tabs";
import type { CoverageRow, StrategyEntry, SymbolInfo, Tab } from "./types";

const initialTabs = loadPersistedTabs();

export default function App() {
  const [coverage, setCoverage] = useState<CoverageRow[] | null>(null);
  const [offline, setOffline] = useState(false);

  const [tabs, setTabs] = useState<Tab[]>(() => initialTabs?.tabs ?? [newTab()]);
  const [activeId, setActiveId] = useState<string>(() => initialTabs?.activeId ?? tabs[0].id);

  const [files, setFiles] = useState<StrategyEntry[]>([]);

  // Shared layout (pane sizes, in pixels) — one layout for whichever window is active.
  const [topHeight, setTopHeight] = useState(() => Math.round(window.innerHeight * 0.5));
  const [leftWidth, setLeftWidth] = useState(() => Math.round(window.innerWidth * 0.5));

  useEffect(() => {
    api
      .coverage()
      .then((rows) => {
        setCoverage(rows);
        setOffline(false);
      })
      .catch(() => setOffline(true));
  }, []);

  const loadFiles = () => {
    api.strategies().then(setFiles).catch(() => setFiles([]));
  };
  useEffect(loadFiles, []);

  // Restored windows only carry a filename in their snapshot — fetch each one's source once.
  useEffect(() => {
    for (const tab of tabs) {
      if (tab.filename) {
        api
          .strategy(tab.filename)
          .then((entry) => updateTab(tab.id, { source: entry.source ?? "", meta: entry }))
          .catch(() => undefined);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => savePersistedTabs(tabs, activeId), [tabs, activeId]);

  const symbols: SymbolInfo[] = useMemo(() => {
    const bySymbol = new Map<string, { first: string; last: string; months: number }>();
    for (const row of coverage ?? []) {
      if (!row.bar_days) continue;
      const month = `${row.year}-${String(row.month).padStart(2, "0")}`;
      const cur = bySymbol.get(row.symbol);
      if (!cur) bySymbol.set(row.symbol, { first: month, last: month, months: 1 });
      else {
        cur.first = month < cur.first ? month : cur.first;
        cur.last = month > cur.last ? month : cur.last;
        cur.months += 1;
      }
    }
    return [...bySymbol.entries()]
      .map(([symbol, v]) => ({ symbol, firstMonth: v.first, lastMonth: v.last, months: v.months }))
      .sort((a, b) => a.symbol.localeCompare(b.symbol));
  }, [coverage]);

  // Fall back to a covered symbol for any window whose default isn't in the dataset.
  useEffect(() => {
    if (!symbols.length) return;
    setTabs((ts) =>
      ts.map((t) => (symbols.some((s) => s.symbol === t.symbol) ? t : { ...t, symbol: symbols[0].symbol })),
    );
  }, [symbols]);

  // ---- window (tab) management ----
  const updateTab = (id: string, patch: Partial<Tab>) => {
    setTabs((ts) => ts.map((t) => (t.id === id ? { ...t, ...patch } : t)));
  };

  const addTab = () => {
    const t = newTab(symbols[0]?.symbol);
    setTabs((ts) => [...ts, t]);
    setActiveId(t.id);
  };

  const closeTab = (id: string) => {
    setTabs((ts) => {
      if (ts.length === 1) return ts; // always keep at least one window open
      const idx = ts.findIndex((t) => t.id === id);
      const next = ts.filter((t) => t.id !== id);
      if (id === activeId) setActiveId((next[idx - 1] ?? next[0]).id);
      return next;
    });
  };

  // ---- divider dragging (shared layout, applies to whichever window is visible) ----
  const dragRef = useRef<null | "h" | "v">(null);
  useEffect(() => {
    const move = (e: MouseEvent) => {
      if (dragRef.current === "h") {
        setTopHeight(Math.max(140, Math.min(e.clientY, window.innerHeight - 180)));
      } else if (dragRef.current === "v") {
        setLeftWidth(Math.max(280, Math.min(e.clientX, window.innerWidth - 320)));
      }
    };
    const up = () => {
      dragRef.current = null;
      document.body.style.userSelect = "";
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
    return () => {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
    };
  }, []);
  const startDrag = (which: "h" | "v") => {
    dragRef.current = which;
    document.body.style.userSelect = "none";
  };

  return (
    <div className="app">
      {offline && (
        <div className="banner">
          Backend not reachable — start it with <code>python -m webui</code> (port 8765), then reload.
        </div>
      )}

      <TabBar tabs={tabs} activeId={activeId} onSelect={setActiveId} onClose={closeTab} onAdd={addTab} />

      {tabs.map((tab) => (
        // Every window stays mounted so switching back doesn't lose chart zoom, chat
        // history, or in-flight run polling — only the active one is actually shown.
        <div key={tab.id} style={{ display: tab.id === activeId ? "contents" : "none" }}>
          <Workspace
            tab={tab}
            onChange={(patch) => updateTab(tab.id, patch)}
            symbols={symbols}
            files={files}
            onFilesChange={loadFiles}
            topHeight={topHeight}
            leftWidth={leftWidth}
            onDrag={startDrag}
          />
        </div>
      ))}
    </div>
  );
}
