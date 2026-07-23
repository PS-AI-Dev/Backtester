import { useEffect, useState } from "react";

import ChartPage from "./ChartPage";

interface ChartTab {
  id: string;
  symbol: string;
}

const STORAGE_KEY = "tv:chart-tabs";

function loadTabs(): { tabs: ChartTab[]; activeId: string } {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "");
    if (Array.isArray(saved.tabs) && saved.tabs.length) return saved;
  } catch {
    /* first launch */
  }
  const tab: ChartTab = { id: crypto.randomUUID(), symbol: "NIFTY" };
  return { tabs: [tab], activeId: tab.id };
}

/** Multiple independent chart windows, TradingView-tab style — each keeps its own
 * symbol/day/indicators/appearance (ChartPage already owns all of that internally). */
export default function ChartWorkspace() {
  const [{ tabs, activeId }, setState] = useState(loadTabs);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ tabs, activeId }));
  }, [tabs, activeId]);

  const select = (id: string) => setState((s) => ({ ...s, activeId: id }));

  const add = () =>
    setState((s) => {
      const tab: ChartTab = { id: crypto.randomUUID(), symbol: "NIFTY" };
      return { tabs: [...s.tabs, tab], activeId: tab.id };
    });

  const close = (id: string) =>
    setState((s) => {
      if (s.tabs.length === 1) return s; // always keep at least one window open
      const remaining = s.tabs.filter((t) => t.id !== id);
      return { tabs: remaining, activeId: s.activeId === id ? remaining[remaining.length - 1].id : s.activeId };
    });

  const relabel = (id: string, symbol: string) =>
    setState((s) => ({ ...s, tabs: s.tabs.map((t) => (t.id === id ? { ...t, symbol } : t)) }));

  return (
    <div className="chart-workspace">
      <div className="chart-tabs">
        {tabs.map((tab) => (
          <div
            key={tab.id}
            className={`chart-tab ${tab.id === activeId ? "active" : ""}`}
            onClick={() => select(tab.id)}
          >
            <span className="chart-tab-label">{tab.symbol}</span>
            {tabs.length > 1 && (
              <button
                className="chart-tab-close"
                aria-label="Close window"
                onClick={(e) => {
                  e.stopPropagation();
                  close(tab.id);
                }}
              >
                ×
              </button>
            )}
          </div>
        ))}
        <button className="chart-tab-add" title="New chart window" onClick={add}>
          +
        </button>
      </div>
      <div className="chart-workspace-body">
        {tabs.map((tab) => (
          // Every window stays mounted so switching back doesn't lose zoom, the
          // selected day, or overlays — only the active one is actually shown.
          <div key={tab.id} style={{ display: tab.id === activeId ? "contents" : "none" }}>
            <ChartPage initialSymbol={tab.symbol} onSymbolChange={(symbol) => relabel(tab.id, symbol)} />
          </div>
        ))}
      </div>
    </div>
  );
}
