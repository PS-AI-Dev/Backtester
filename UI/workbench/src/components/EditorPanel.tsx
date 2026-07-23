import Editor from "@monaco-editor/react";
import { useCallback, useEffect, useState } from "react";

import { api } from "../api";
import type { RefineContext, StrategyEntry, SymbolInfo } from "../types";
import AIChat from "./AIChat";

interface Props {
  symbols: SymbolInfo[];
  refine: RefineContext | null;
  onRefineConsumed: () => void;
  onRunLaunched: (runId: string) => void;
}

const NEW_FILE_TEMPLATE = `"""New strategy — describe it to the AI assistant on the right,
or write it by hand against the backtester strategy contract."""
`;

export default function EditorPanel({ symbols, refine, onRefineConsumed, onRunLaunched }: Props) {
  const [files, setFiles] = useState<StrategyEntry[]>([]);
  const [filename, setFilename] = useState<string | null>(null);
  const [source, setSource] = useState("");
  const [dirty, setDirty] = useState(false);
  const [meta, setMeta] = useState<StrategyEntry | null>(null);
  const [status, setStatus] = useState<string | null>(null);

  const [symbol, setSymbol] = useState("NIFTY");
  const [startMonth, setStartMonth] = useState("");
  const [endMonth, setEndMonth] = useState("");
  const [cash, setCash] = useState(500000);
  const [params, setParams] = useState("{}");
  const [launching, setLaunching] = useState(false);

  const loadList = useCallback(() => {
    api.strategies().then(setFiles).catch(() => setFiles([]));
  }, []);
  useEffect(loadList, [loadList]);

  useEffect(() => {
    if (symbols.length && !symbols.some((s) => s.symbol === symbol)) setSymbol(symbols[0].symbol);
    if (symbols.length && !startMonth) {
      const info = symbols.find((s) => s.symbol === symbol) ?? symbols[0];
      setStartMonth(info.lastMonth);
      setEndMonth(info.lastMonth);
    }
  }, [symbols, symbol, startMonth]);

  // A pointer arriving from a report opens the strategy that run used.
  useEffect(() => {
    if (refine && refine.strategyFile && refine.strategyFile !== filename) {
      void openFile(refine.strategyFile);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refine]);

  const applyMeta = (entry: StrategyEntry) => {
    setMeta(entry);
    if (entry.params?.length) {
      setParams(JSON.stringify(Object.fromEntries(entry.params.map((p) => [p.name, p.default]))));
    }
  };

  const openFile = async (name: string) => {
    try {
      const entry = await api.strategy(name);
      setFilename(name);
      setSource(entry.source ?? "");
      setDirty(false);
      applyMeta(entry);
      setStatus(null);
    } catch (e: any) {
      setStatus(`Open failed: ${e.message ?? e}`);
    }
  };

  const newFile = () => {
    const name = window.prompt("New strategy filename (snake_case.py):", "my_strategy.py");
    if (!name) return;
    setFilename(name);
    setSource(NEW_FILE_TEMPLATE);
    setMeta(null);
    setDirty(true);
    setStatus(null);
  };

  const save = async () => {
    if (!filename) return;
    try {
      const entry = await api.saveStrategy(filename, source);
      setDirty(false);
      applyMeta(entry);
      setStatus(null);
      loadList();
    } catch (e: any) {
      setStatus(`Save failed: ${e.message ?? e}`);
    }
  };

  const openGenerated = (name: string, code: string) => {
    setFilename(name);
    setSource(code);
    setMeta(null);
    setDirty(true);
  };

  const launch = async () => {
    if (!filename) {
      setStatus("Open or create a strategy file first.");
      return;
    }
    let parsedParams: Record<string, unknown>;
    try {
      parsedParams = JSON.parse(params || "{}");
    } catch {
      setStatus("Params must be valid JSON.");
      return;
    }
    setLaunching(true);
    setStatus(null);
    try {
      if (dirty) await save();
      const { id } = await api.launchRun({
        strategy_file: filename,
        strategy_params: parsedParams,
        symbol,
        start_month: startMonth,
        end_month: endMonth,
        initial_cash: cash,
        parent_run_id: refine?.parentRunId ?? null,
      });
      if (refine) onRefineConsumed();
      onRunLaunched(id);
    } catch (e: any) {
      setStatus(`Run failed to launch: ${e.message ?? e}`);
    } finally {
      setLaunching(false);
    }
  };

  return (
    <div className="editor-panel">
      <div className="editor-main">
        <div className="editor-toolbar">
          <select value={filename ?? ""} onChange={(e) => e.target.value && void openFile(e.target.value)}>
            <option value="">{filename && dirty ? `${filename} (unsaved)` : "Open strategy…"}</option>
            {files.map((f) => (
              <option key={f.filename} value={f.filename}>
                {f.filename}
              </option>
            ))}
          </select>
          <button onClick={newFile}>New</button>
          <button onClick={() => void save()} disabled={!filename || !dirty}>
            Save{dirty ? " •" : ""}
          </button>
          {meta &&
            (meta.valid ? (
              <span className="status-ok">✓ valid strategy module</span>
            ) : (
              meta.error && <span className="status-bad" title={meta.error}>✗ {meta.error}</span>
            ))}
          {status && <span className="status-bad">{status}</span>}
        </div>
        <div className="editor-host">
          <Editor
            height="100%"
            language="python"
            theme="vs-dark"
            path={filename ?? "untitled.py"}
            value={source}
            onChange={(v) => {
              setSource(v ?? "");
              setDirty(true);
            }}
            options={{ minimap: { enabled: false }, fontSize: 13, scrollBeyondLastLine: false }}
          />
        </div>
        <div className="run-bar">
          {refine && (
            <span className="refine-chip">
              follow-up of {refine.parentRunId}
              <button onClick={onRefineConsumed}>×</button>
            </span>
          )}
          <label>Symbol</label>
          <select value={symbol} onChange={(e) => setSymbol(e.target.value)}>
            {(symbols.length ? symbols.map((s) => s.symbol) : ["NIFTY"]).map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
          <label>From</label>
          <input type="month" value={startMonth} onChange={(e) => setStartMonth(e.target.value)} />
          <label>To</label>
          <input type="month" value={endMonth} onChange={(e) => setEndMonth(e.target.value)} />
          <label>Cash</label>
          <input
            className="cash"
            type="number"
            value={cash}
            onChange={(e) => setCash(Number(e.target.value))}
          />
          <label>Params</label>
          <input className="params" value={params} onChange={(e) => setParams(e.target.value)} />
          <button className="primary" onClick={() => void launch()} disabled={launching || !filename}>
            {launching ? "Launching…" : "▶ Run Backtest"}
          </button>
        </div>
      </div>
      <AIChat
        filename={filename}
        source={source}
        refine={refine}
        onOpenGenerated={openGenerated}
        onSaved={loadList}
      />
    </div>
  );
}
