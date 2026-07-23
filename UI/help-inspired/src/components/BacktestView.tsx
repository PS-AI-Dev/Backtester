import { useCallback, useEffect, useMemo, useState } from "react";

import { api } from "../api";
import { extractPointers, Markdown, type Pointer } from "../markdown";
import type { RefineContext, RunEntry, RunResults, SymbolInfo, TradeOverlay } from "../types";
import EquityChart from "./EquityChart";

const STATUS_COLOR: Record<string, string> = {
  done: "#0ca30c",
  failed: "#d03b3b",
  cancelled: "#898781",
  running: "#c98500",
  starting: "#c98500",
};

const inr = (v: number) =>
  `${v < 0 ? "−" : "+"}₹${Math.abs(v).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;

interface Props {
  filename: string | null;
  symbols: SymbolInfo[];
  chartSymbol: string;
  parentRunId: string | null;
  selectedRunId: string | null;
  onSelectRun: (id: string | null) => void;
  onRunLaunched: (id: string) => void;
  onOverlay: (overlay: TradeOverlay | null) => void;
  onRefine: (ctx: RefineContext) => void;
}

export default function BacktestView({
  filename,
  symbols,
  chartSymbol,
  parentRunId,
  selectedRunId,
  onSelectRun,
  onRunLaunched,
  onOverlay,
  onRefine,
}: Props) {
  // Run form
  const [symbol, setSymbol] = useState(chartSymbol);
  const [startMonth, setStartMonth] = useState("");
  const [endMonth, setEndMonth] = useState("");
  const [cash, setCash] = useState(500000);
  const [params, setParams] = useState("{}");
  const [launching, setLaunching] = useState(false);
  const [status, setStatus] = useState<string | null>(null);

  // Results
  const [runs, setRuns] = useState<RunEntry[]>([]);
  const [results, setResults] = useState<RunResults | null>(null);
  const [analysis, setAnalysis] = useState<string | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  const refresh = useCallback(() => {
    api.runs().then(setRuns).catch(() => setRuns([]));
  }, []);
  useEffect(refresh, [refresh]);

  // Default the run symbol/dates from coverage the first time it's available.
  useEffect(() => {
    if (!symbols.length) return;
    const info = symbols.find((s) => s.symbol === symbol) ?? symbols[0];
    setSymbol(info.symbol);
    if (!startMonth) {
      setStartMonth(info.lastMonth);
      setEndMonth(info.lastMonth);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [symbols]);

  const anyActive = runs.some((r) => ["running", "starting"].includes(r.progress.status));
  useEffect(() => {
    if (!anyActive) return;
    const timer = setInterval(refresh, 3000);
    return () => clearInterval(timer);
  }, [anyActive, refresh]);

  const selected = runs.find((r) => r.id === selectedRunId) ?? null;

  // Load results + any existing analysis for the selected run; emit trade overlay.
  useEffect(() => {
    setResults(null);
    setAnalysis(null);
    setNote(null);
    onOverlay(null);
    if (!selected || !selected.results) return;
    let stale = false;
    api
      .results(selected.id)
      .then((r) => {
        if (stale) return;
        setResults(r);
        onOverlay({
          runId: selected.id,
          symbol: selected.config.symbol ?? chartSymbol,
          markers: r.monthly
            .filter((m) => m.trades > 0)
            .map((m) => ({ date: m.expiry, pnl: m.month_pnl, label: inr(m.month_pnl) })),
        });
      })
      .catch((e) => !stale && setNote(String(e.message ?? e)));
    api
      .analysis(selected.id)
      .then((a) => !stale && setAnalysis(a.markdown))
      .catch(() => undefined); // none yet — that's fine
    return () => {
      stale = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedRunId, selected?.results != null]);

  // Roots first (newest first), each followed by its follow-up children.
  const ordered = useMemo(() => {
    const ids = new Set(runs.map((r) => r.id));
    const children = new Map<string, RunEntry[]>();
    const roots: RunEntry[] = [];
    for (const run of runs) {
      const parent = run.config.parent_run_id;
      if (parent && ids.has(parent)) children.set(parent, [...(children.get(parent) ?? []), run]);
      else roots.push(run);
    }
    const out: { run: RunEntry; child: boolean }[] = [];
    const push = (run: RunEntry, child: boolean) => {
      out.push({ run, child });
      for (const c of children.get(run.id) ?? []) push(c, true);
    };
    roots.forEach((r) => push(r, false));
    return out;
  }, [runs]);

  const launch = async () => {
    if (!filename) {
      setStatus("Open or create a strategy file first (Editor tab).");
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
      const { id } = await api.launchRun({
        strategy_file: filename,
        strategy_params: parsedParams,
        symbol,
        start_month: startMonth,
        end_month: endMonth,
        initial_cash: cash,
        parent_run_id: parentRunId,
      });
      onRunLaunched(id);
      refresh();
    } catch (e: any) {
      setStatus(`Run failed to launch: ${e.message ?? e}`);
    } finally {
      setLaunching(false);
    }
  };

  const analyze = async () => {
    if (!selected) return;
    setAnalyzing(true);
    setNote(null);
    try {
      const { markdown } = await api.createAnalysis(selected.id);
      setAnalysis(markdown);
    } catch (e: any) {
      setNote(`Analysis failed: ${e.message ?? e}`);
    } finally {
      setAnalyzing(false);
    }
  };

  const stats = selected?.results ?? null;
  const trades = results?.trades ?? [];
  const wins = trades.filter((t) => t.realized_pnl > 0);
  const losses = trades.filter((t) => t.realized_pnl < 0);
  const grossWin = wins.reduce((a, t) => a + t.realized_pnl, 0);
  const grossLoss = -losses.reduce((a, t) => a + t.realized_pnl, 0);
  const profitFactor = grossLoss > 0 ? grossWin / grossLoss : null;
  const calmar =
    stats && stats.max_dd_pct > 0 && stats.cagr_pct != null ? stats.cagr_pct / stats.max_dd_pct : null;
  const pointerGroups = useMemo(() => {
    const pointers = analysis ? extractPointers(analysis) : [];
    const groups = new Map<string, Pointer[]>();
    for (const p of pointers) groups.set(p.category, [...(groups.get(p.category) ?? []), p]);
    return [...groups.entries()];
  }, [analysis]);

  const tile = (label: string, value: string, sign?: number) => (
    <div className="tile" key={label}>
      <div className="label">{label}</div>
      <div className={`value ${sign === undefined ? "" : sign >= 0 ? "pos" : "neg"}`}>{value}</div>
    </div>
  );

  const symbolOptions = symbols.length ? symbols.map((s) => s.symbol) : [chartSymbol];

  return (
    <div className="backtest-view">
      <div className="bt-form">
        {parentRunId && <span className="refine-chip">follow-up of {parentRunId}</span>}
        <div className="bt-field">
          <label>Strategy</label>
          <span className="bt-file">{filename ?? "— none open —"}</span>
        </div>
        <div className="bt-field">
          <label>Symbol</label>
          <select value={symbol} onChange={(e) => setSymbol(e.target.value)}>
            {symbolOptions.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </div>
        <div className="bt-field">
          <label>From</label>
          <input type="month" value={startMonth} onChange={(e) => setStartMonth(e.target.value)} />
        </div>
        <div className="bt-field">
          <label>To</label>
          <input type="month" value={endMonth} onChange={(e) => setEndMonth(e.target.value)} />
        </div>
        <div className="bt-field">
          <label>Cash</label>
          <input type="number" value={cash} onChange={(e) => setCash(Number(e.target.value))} />
        </div>
        <div className="bt-field grow">
          <label>Params (JSON)</label>
          <input className="params" value={params} onChange={(e) => setParams(e.target.value)} />
        </div>
        <button className="primary run-btn" onClick={() => void launch()} disabled={launching || !filename}>
          {launching ? "Launching…" : "▶ Run Backtest"}
        </button>
        {status && <span className="status-bad">{status}</span>}
      </div>

      <div className="bt-body">
        <div className="run-list">
          {!ordered.length && (
            <div className="hint" style={{ padding: 8 }}>
              No backtests yet — run one above.
            </div>
          )}
          {ordered.map(({ run, child }) => (
            <div
              key={run.id}
              className={`run-item ${child ? "child" : ""} ${run.id === selectedRunId ? "selected" : ""}`}
              onClick={() => onSelectRun(run.id)}
            >
              <span
                className="dot"
                style={{ background: STATUS_COLOR[run.progress.status] ?? "#898781" }}
                title={run.progress.status}
              />
              <span className="meta">
                <div className="name">{run.config.strategy_file ?? run.id}</div>
                <div className="sub">
                  {run.id.slice(0, 15)} · {run.config.symbol} · {run.progress.status}
                </div>
              </span>
            </div>
          ))}
        </div>

        <div className="run-detail">
          {!selected && <div className="spinner">Select a run to see its report.</div>}
          {selected && (
            <>
              <div className="run-head">
                <span className="id">{selected.id}</span>
                <button className="primary" onClick={() => void analyze()} disabled={analyzing || !selected.results}>
                  {analyzing ? "Analyzing…" : analysis ? "Re-analyze with AI" : "Analyze with AI"}
                </button>
              </div>

              {["running", "starting"].includes(selected.progress.status) && (
                <p className="hint">
                  Running… {selected.progress.months_done ?? 0} month(s) done. This panel refreshes
                  automatically.
                </p>
              )}
              {selected.progress.status === "failed" && (
                <p style={{ color: "#d03b3b" }}>Run failed: {selected.progress.error ?? "unknown error"}</p>
              )}
              {note && <p style={{ color: "#d03b3b" }}>{note}</p>}

              {stats && (
                <div className="tiles">
                  {tile("Return", `${stats.total_return_pct}%`, stats.total_return_pct)}
                  {tile("CAGR", `${stats.cagr_pct}%`, stats.cagr_pct)}
                  {tile("Max drawdown", `−${stats.max_dd_pct}%`, -1)}
                  {tile("Calmar", calmar === null ? "—" : calmar.toFixed(2), calmar ?? undefined)}
                  {tile(
                    "Profit factor",
                    profitFactor === null ? "—" : profitFactor.toFixed(2),
                    profitFactor === null ? undefined : profitFactor - 1,
                  )}
                  {tile("Total trades", String(trades.length))}
                  {tile("Positive", String(wins.length), 1)}
                  {tile("Negative", String(losses.length), losses.length ? -1 : 1)}
                  {tile("Win rate", trades.length ? `${Math.round((wins.length / trades.length) * 100)}%` : "—")}
                  {tile("Final equity", `₹${Number(stats.final).toLocaleString("en-IN")}`, stats.total_pnl)}
                </div>
              )}

              {results && results.daily.length > 0 && (
                <>
                  <h3>Equity curve</h3>
                  <EquityChart daily={results.daily} />
                </>
              )}

              {analysis && (
                <>
                  <h3>AI analysis</h3>
                  <Markdown text={analysis} />
                  {pointerGroups.length > 0 && (
                    <>
                      <h3>Improvement pointers</h3>
                      {pointerGroups.map(([category, group]) => (
                        <div key={category} className="pointer-group">
                          <span className="pointer-category">{category}</span>
                          {group.map((p, i) => (
                            <div key={i} className="pointer-card">
                              <span className="txt">{p.text}</span>
                              <button
                                className="primary"
                                onClick={() =>
                                  onRefine({
                                    parentRunId: selected.id,
                                    strategyFile: selected.config.strategy_file,
                                    text: p.text,
                                  })
                                }
                              >
                                Refine in chat →
                              </button>
                            </div>
                          ))}
                        </div>
                      ))}
                    </>
                  )}
                </>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
