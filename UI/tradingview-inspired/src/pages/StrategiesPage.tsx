import Editor from "@monaco-editor/react";
import { useEffect, useState } from "react";

import { StrategyMeta, api } from "../api";
import { useTheme } from "../App";

const TEMPLATE = `"""New strategy — fill in NAME/DESCRIPTION/PARAMS and create()."""

from typing import Sequence

from backtester.strategy.base import MarketView, Strategy
from backtester.strategy.orders import ComboOrder

NAME = "My strategy"
DESCRIPTION = "What it does, in one sentence."
PARAMS = [
    {"name": "quantity", "label": "Lots per leg", "type": "int", "default": 1},
]


class MyStrategy(Strategy):
    def __init__(self, month, quantity: int) -> None:
        self._month = month  # .year .month .symbol .expiry
        self._quantity = quantity

    def on_bar(self, market: MarketView) -> Sequence[ComboOrder]:
        # Called once per minute bar. Must be FLAT again by month end —
        # the runner executes month-chunks and fails a run that is not.
        return []


def create(params: dict, month) -> Strategy:
    return MyStrategy(month, quantity=int(params["quantity"]))
`;

export default function StrategiesPage() {
  const theme = useTheme();
  const [items, setItems] = useState<StrategyMeta[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [source, setSource] = useState("");
  const [meta, setMeta] = useState<StrategyMeta | null>(null);
  const [dirty, setDirty] = useState(false);
  const [note, setNote] = useState("");

  const reload = () =>
    api.get<StrategyMeta[]>("/api/strategies").then((list) => {
      setItems(list);
      if (selected && !list.some((s) => s.filename === selected)) setSelected(null);
    });
  useEffect(() => { reload(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const open = async (filename: string) => {
    const full = await api.get<StrategyMeta>(`/api/strategies/${filename}`);
    setSelected(filename);
    setSource(full.source ?? "");
    setMeta(full);
    setDirty(false);
    setNote("");
  };

  const save = async () => {
    if (!selected) return;
    const saved = await api.put<StrategyMeta>(`/api/strategies/${selected}`, { source });
    setMeta(saved);
    setDirty(false);
    setNote(saved.error ? "" : "Saved.");
    reload();
  };

  const create = async () => {
    const name = prompt("Filename (e.g. my_strategy.py):");
    if (!name) return;
    await api.put(`/api/strategies/${name}`, { source: TEMPLATE });
    await reload();
    open(name);
  };

  const duplicate = async () => {
    if (!selected) return;
    const name = prompt("Duplicate as:", selected.replace(".py", "_copy.py"));
    if (!name) return;
    await api.put(`/api/strategies/${name}`, { source });
    await reload();
    open(name);
  };

  const remove = async () => {
    if (!selected || !confirm(`Delete ${selected}?`)) return;
    await api.del(`/api/strategies/${selected}`);
    setSelected(null);
    reload();
  };

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Strategies</h1>
          <p className="sub">Python strategy files the runner can execute month by month.</p>
        </div>
        <button className="btn primary" onClick={create}>New strategy</button>
      </div>

      <div className="split">
        <div className="list">
          {items.map((s) => (
            <button
              key={s.filename}
              className={`item ${selected === s.filename ? "sel" : ""}`}
              onClick={() => open(s.filename)}
            >
              <div className="t">{s.name ?? s.filename}</div>
              <div className={s.error ? "d error" : "d"}>
                {s.error ? "⚠ invalid — open to fix" : s.description}
              </div>
              <div className="m">{s.filename} · {s.modified.replace("T", " ")}</div>
            </button>
          ))}
          {items.length === 0 && (
            <div className="card empty">No strategy files yet — create one to get started.</div>
          )}
        </div>

        <div className="card">
          {selected ? (
            <>
              <div className="card-head">
                <h2 className="num">{selected}{dirty ? " *" : ""}</h2>
                <div className="row">
                  <button className="btn sm" onClick={duplicate}>Duplicate</button>
                  <button className="btn sm danger" onClick={remove}>Delete</button>
                  <button className="btn sm primary" onClick={save} disabled={!dirty}>Save</button>
                </div>
              </div>
              {meta?.error && <p className="error" style={{ marginTop: 0 }}>{meta.error}</p>}
              {note && <p className="muted" style={{ marginTop: 0 }}>{note}</p>}
              <div className="editor-frame">
                <Editor
                  height="62vh"
                  language="python"
                  theme={theme === "dark" ? "vs-dark" : "light"}
                  value={source}
                  onChange={(v) => { setSource(v ?? ""); setDirty(true); }}
                  options={{ minimap: { enabled: false }, fontSize: 13, scrollBeyondLastLine: false, padding: { top: 12 } }}
                />
              </div>
            </>
          ) : (
            <div className="empty">Select a strategy to edit, or create a new one.</div>
          )}
        </div>
      </div>
    </>
  );
}
