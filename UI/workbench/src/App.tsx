import { useEffect, useMemo, useState } from "react";

import { api } from "./api";
import ChartView from "./components/ChartView";
import Dock from "./components/Dock";
import EditorPanel from "./components/EditorPanel";
import ResultsPanel from "./components/ResultsPanel";
import TabBar from "./components/TabBar";
import type { ChartTabState, CoverageRow, SymbolInfo, TradeOverlay } from "./types";

const TABS_KEY = "wb:tabs";

function defaultTab(symbol: string): ChartTabState {
  return {
    id: `t${Date.now()}${Math.random().toString(36).slice(2, 6)}`,
    symbol,
    tf: "1D",
    indicators: [],
    dockTab: "editor",
    selectedRunId: null,
    overlay: null,
    refine: null,
  };
}

function restoreTabs(): { tabs: ChartTabState[]; activeId: string } {
  try {
    const saved = JSON.parse(localStorage.getItem(TABS_KEY) ?? "");
    if (Array.isArray(saved.tabs) && saved.tabs.length) {
      // Older snapshots may predate the dock/results/refine fields — backfill them.
      const tabs: ChartTabState[] = saved.tabs.map((t: Partial<ChartTabState>) => ({
        ...defaultTab(t.symbol ?? "NIFTY"),
        ...t,
      }));
      return { tabs, activeId: saved.activeId ?? tabs[0].id };
    }
  } catch {
    /* first launch */
  }
  const tab = defaultTab("NIFTY");
  return { tabs: [tab], activeId: tab.id };
}

export default function App() {
  const [{ tabs, activeId }, setTabState] = useState(restoreTabs);
  const [coverage, setCoverage] = useState<CoverageRow[] | null>(null);
  const [offline, setOffline] = useState(false);

  // Shared dock chrome (open/height) — content (editor/results, which run, refine) is per tab.
  const [dockOpen, setDockOpen] = useState(true);
  const [dockHeight, setDockHeight] = useState(340);

  useEffect(() => {
    api
      .coverage()
      .then((rows) => {
        setCoverage(rows);
        setOffline(false);
      })
      .catch(() => setOffline(true));
  }, []);

  useEffect(() => {
    // Persist chart identity + dock selection; run results/chat history are re-fetched or re-typed.
    const snapshot = tabs.map(({ id, symbol, tf, indicators, dockTab, selectedRunId }) => ({
      id,
      symbol,
      tf,
      indicators,
      dockTab,
      selectedRunId,
    }));
    localStorage.setItem(TABS_KEY, JSON.stringify({ tabs: snapshot, activeId }));
  }, [tabs, activeId]);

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

  const updateTab = (id: string, patch: Partial<ChartTabState>) =>
    setTabState((s) => ({ ...s, tabs: s.tabs.map((t) => (t.id === id ? { ...t, ...patch } : t)) }));

  const addTab = (symbol: string) =>
    setTabState((s) => {
      const tab = defaultTab(symbol);
      return { tabs: [...s.tabs, tab], activeId: tab.id };
    });

  const closeTab = (id: string) =>
    setTabState((s) => {
      if (s.tabs.length === 1) return s; // always keep at least one window open
      const remaining = s.tabs.filter((t) => t.id !== id);
      return {
        tabs: remaining,
        activeId: s.activeId === id ? remaining[remaining.length - 1].id : s.activeId,
      };
    });

  // A report's "Show trades on chart": reuse a daily tab of that symbol or open one.
  const showTrades = (next: TradeOverlay) => {
    setTabState((s) => {
      const existing = s.tabs.find((t) => t.symbol === next.symbol && t.tf === "1D");
      if (existing) {
        return {
          tabs: s.tabs.map((t) => (t.id === existing.id ? { ...t, overlay: next } : t)),
          activeId: existing.id,
        };
      }
      const tab = { ...defaultTab(next.symbol), overlay: next };
      return { tabs: [...s.tabs, tab], activeId: tab.id };
    });
  };

  return (
    <div className="workbench">
      <TabBar
        tabs={tabs}
        activeId={activeId}
        symbols={symbols}
        onSelect={(id) => setTabState((s) => ({ ...s, activeId: id }))}
        onClose={closeTab}
        onAdd={addTab}
      />
      {offline && (
        <div className="banner">
          Backend not reachable — start it with <code>python -m webui</code> (port 8765), then reload.
        </div>
      )}

      {tabs.map((tab) => (
        // Every window stays mounted so switching back doesn't lose chart zoom, chat
        // history, or in-flight run polling — only the active one is actually shown.
        <div key={tab.id} style={{ display: tab.id === activeId ? "contents" : "none" }}>
          <ChartView
            tab={tab}
            info={symbols.find((s) => s.symbol === tab.symbol)}
            overlay={tab.overlay}
            onUpdate={(patch) => updateTab(tab.id, patch)}
          />
          <Dock
            open={dockOpen}
            height={dockHeight}
            tab={tab.dockTab}
            onToggle={() => setDockOpen(!dockOpen)}
            onTab={(dockTab) => updateTab(tab.id, { dockTab })}
            onHeight={setDockHeight}
          >
            {tab.dockTab === "editor" ? (
              <EditorPanel
                symbols={symbols}
                refine={tab.refine}
                onRefineConsumed={() => updateTab(tab.id, { refine: null })}
                onRunLaunched={(runId) => updateTab(tab.id, { selectedRunId: runId, dockTab: "results" })}
              />
            ) : (
              <ResultsPanel
                selectedRunId={tab.selectedRunId}
                onSelectRun={(id) => updateTab(tab.id, { selectedRunId: id })}
                onShowTrades={showTrades}
                onRefine={(refine) => updateTab(tab.id, { refine, dockTab: "editor" })}
              />
            )}
          </Dock>
        </div>
      ))}
    </div>
  );
}
