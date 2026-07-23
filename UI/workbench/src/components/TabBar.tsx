import { useEffect, useRef, useState } from "react";

import type { ChartTabState, SymbolInfo } from "../types";

interface Props {
  tabs: ChartTabState[];
  activeId: string;
  symbols: SymbolInfo[];
  onSelect: (id: string) => void;
  onClose: (id: string) => void;
  onAdd: (symbol: string) => void;
}

export default function TabBar({ tabs, activeId, symbols, onSelect, onClose, onAdd }: Props) {
  const [searching, setSearching] = useState(false);
  const [query, setQuery] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (searching) inputRef.current?.focus();
  }, [searching]);

  const matches = symbols.filter((s) => s.symbol.toLowerCase().includes(query.trim().toLowerCase()));

  const pick = (symbol: string) => {
    onAdd(symbol);
    setSearching(false);
    setQuery("");
  };

  return (
    <div className="tabbar">
      <span className="brand">WORKBENCH</span>
      {tabs.map((tab) => (
        <span
          key={tab.id}
          className={`tab ${tab.id === activeId ? "active" : ""}`}
          onClick={() => onSelect(tab.id)}
        >
          {tab.symbol} <span className="tf">{tab.tf}</span>
          {tabs.length > 1 && (
            <button
              className="close"
              title="Close tab"
              onClick={(e) => {
                e.stopPropagation();
                onClose(tab.id);
              }}
            >
              ×
            </button>
          )}
        </span>
      ))}
      <button className="tab-add" title="New chart tab" onClick={() => setSearching(!searching)}>
        +
      </button>
      {searching && (
        <div className="symbol-search">
          <input
            ref={inputRef}
            placeholder="Search ticker…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && matches.length) pick(matches[0].symbol);
              if (e.key === "Escape") setSearching(false);
            }}
          />
          {matches.map((s, i) => (
            <div key={s.symbol} className={`row ${i === 0 ? "hot" : ""}`} onClick={() => pick(s.symbol)}>
              <span>{s.symbol}</span>
              <span className="range">
                {s.firstMonth} → {s.lastMonth} · {s.months} mo
              </span>
            </div>
          ))}
          {!matches.length && <div className="empty">No ticker in the dataset matches.</div>}
        </div>
      )}
    </div>
  );
}
