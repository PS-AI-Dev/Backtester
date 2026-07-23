import Editor from "@monaco-editor/react";
import { useEffect, useState } from "react";

import { AIStrategy, StrategyMeta, api } from "../api";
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
  const [aiOpen, setAiOpen] = useState(false);

  const reload = () =>
    api.get<StrategyMeta[]>("/api/strategies").then((list) => {
      setItems(list);
      if (selected && !list.some((s) => s.filename === selected)) setSelected(null);
    });
  useEffect(() => { reload(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const open = async (filename: string) => {
    const full = await api.get<StrategyMeta>(`/api/strategies/${filename}`);
    setAiOpen(false);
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
    <div className="split">
      <div>
        <div className="row" style={{ marginBottom: 10, justifyContent: "space-between" }}>
          <h2>Strategies</h2>
          <div className="row">
            <button onClick={() => { setAiOpen(true); setSelected(null); }}>✨ AI</button>
            <button className="primary" onClick={create}>New</button>
          </div>
        </div>
        <div className="list">
          {items.map((s) => (
            <button
              key={s.filename}
              className={`item ${selected === s.filename ? "sel" : ""}`}
              onClick={() => open(s.filename)}
            >
              <div className="t">{s.name ?? s.filename}</div>
              <div className="d">
                {s.error ? "⚠ invalid — open to fix" : s.description}
              </div>
              <div className="d num">{s.filename} · {s.modified.replace("T", " ")}</div>
            </button>
          ))}
          {items.length === 0 && <p className="muted">No strategy files yet.</p>}
        </div>
      </div>

      <div className="card">
        {aiOpen ? (
          <AiCreate onSaved={async (filename) => { await reload(); open(filename); }} />
        ) : selected ? (
          <>
            <div className="row" style={{ justifyContent: "space-between", marginBottom: 8 }}>
              <h2 className="num">{selected}{dirty ? " *" : ""}</h2>
              <div className="row">
                <button onClick={duplicate}>Duplicate</button>
                <button className="danger" onClick={remove}>Delete</button>
                <button className="primary" onClick={save} disabled={!dirty}>Save</button>
              </div>
            </div>
            {meta?.error && <p className="error">{meta.error}</p>}
            {note && <p className="muted">{note}</p>}
            <Editor
              height="62vh"
              language="python"
              theme={theme === "dark" ? "vs-dark" : "light"}
              value={source}
              onChange={(v) => { setSource(v ?? ""); setDirty(true); }}
              options={{ minimap: { enabled: false }, fontSize: 13, scrollBeyondLastLine: false }}
            />
          </>
        ) : (
          <p className="muted">Select a strategy to edit, or create a new one.</p>
        )}
      </div>
    </div>
  );
}

function AiCreate({ onSaved }: { onSaved: (filename: string) => void }) {
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<AIStrategy | null>(null);
  const [error, setError] = useState("");

  const generate = async () => {
    setBusy(true);
    setError("");
    setResult(null);
    try {
      setResult(await api.post<AIStrategy>("/api/ai/strategies/generate", { description }));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    if (!result) return;
    try {
      await api.put(`/api/strategies/${result.filename}`, { source: result.code });
      onSaved(result.filename);
    } catch (e) {
      setError(String(e));
    }
  };

  return (
    <>
      <h2>Create with AI</h2>
      <p className="muted">
        Describe the strategy in plain English — legs, entry timing, exit rule, sizing.
        You approve the logic; the code is generated and validated for you.
      </p>
      <textarea
        rows={5}
        style={{ width: "100%", boxSizing: "border-box" }}
        placeholder="e.g. Every month sell a strangle 200 points either side of spot on the final expiry, 2 lots, enter on the first trading day after 09:30, hold to expiry."
        value={description}
        onChange={(e) => setDescription(e.target.value)}
        disabled={busy}
      />
      <div className="row" style={{ marginTop: 8 }}>
        <button className="primary" onClick={generate} disabled={busy || !description.trim()}>
          {busy ? "Generating… (can take a minute)" : result ? "Regenerate" : "Generate"}
        </button>
      </div>
      {error && <p className="error">{error}</p>}
      {result && (
        <div style={{ marginTop: 12 }}>
          <h2 className="num">{result.filename}</h2>
          <ul>
            {result.logic.map((point, i) => <li key={i}>{point}</li>)}
          </ul>
          {result.valid ? (
            <>
              <p className="muted">✓ Validated against the strategy contract.</p>
              <button className="primary" onClick={save}>Looks right — save strategy</button>
            </>
          ) : (
            <p className="error">
              Generated code failed validation ({result.error}) — try Regenerate or reword the description.
            </p>
          )}
        </div>
      )}
    </>
  );
}
