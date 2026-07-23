import { useCallback, useEffect, useMemo, useState } from "react";

import { api } from "../api";
import { extractPointers, Markdown } from "../markdown";
import type { RefineContext, RunEntry, RunResults, TradeOverlay } from "../types";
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

const MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

interface Props {
  selectedRunId: string | null;
  onSelectRun: (id: string | null) => void;
  onShowTrades: (overlay: TradeOverlay) => void;
  onRefine: (ctx: RefineContext) => void;
}

export default function ResultsPanel({ selectedRunId, onSelectRun, onShowTrades, onRefine }: Props) {
  const [runs, setRuns] = useState<RunEntry[]>([]);
  const [results, setResults] = useState<RunResults | null>(null);
  const [analysis, setAnalysis] = useState<string | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  const refresh = useCallback(() => {
    api.runs().then(setRuns).catch(() => setRuns([]));
  }, []);
  useEffect(refresh, [refresh]);

  const anyActive = runs.some((r) => ["running", "starting"].includes(r.progress.status));
  useEffect(() => {
    if (!anyActive) return;
    const timer = setInterval(refresh, 3000);
    return () => clearInterval(timer);
  }, [anyActive, refresh]);

  const selected = runs.find((r) => r.id === selectedRunId) ?? null;

  useEffect(() => {
    setResults(null);
    setAnalysis(null);
    setNote(null);
    if (!selected || !selected.results) return;
    let stale = false;
    api
      .results(selected.id)
      .then((r) => !stale && setResults(r))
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
      if (parent && ids.has(parent)) {
        children.set(parent, [...(children.get(parent) ?? []), run]);
      } else {
        roots.push(run);
      }
    }
    const out: { run: RunEntry; child: boolean }[] = [];
    const push = (run: RunEntry, child: boolean) => {
      out.push({ run, child });
      for (const c of children.get(run.id) ?? []) push(c, true);
    };
    roots.forEach((r) => push(r, false));
    return out;
  }, [runs]);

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

  const showTrades = () => {
    if (!selected || !results) return;
    onShowTrades({
      runId: selected.id,
      symbol: selected.config.symbol ?? "NIFTY",
      markers: results.monthly
        .filter((m) => m.trades > 0)
        .map((m) => ({ date: m.expiry, pnl: m.month_pnl, label: inr(m.month_pnl) })),
    });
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

  const monthlyByYear = useMemo(() => {
    const byYear = new Map<string, Map<number, { pnl: number; base: number }>>();
    for (const m of results?.monthly ?? []) {
      const [year, month] = m.month.split("-");
      if (!byYear.has(year)) byYear.set(year, new Map());
      byYear.get(year)!.set(Number(month), { pnl: m.month_pnl, base: m.end_equity - m.month_pnl });
    }
    return byYear;
  }, [results]);
  const maxAbsPnl = Math.max(1, ...(results?.monthly ?? []).map((m) => Math.abs(m.month_pnl)));

  const pointers = analysis ? extractPointers(analysis) : [];

  const tile = (label: string, value: string, sign?: number) => (
    <div className="tile" key={label}>
      <div className="label">{label}</div>
      <div className={`value ${sign === undefined ? "" : sign >= 0 ? "pos" : "neg"}`}>{value}</div>
    </div>
  );

  return (
    <div className="results-panel">
      <div className="run-list">
        {!ordered.length && <div className="hint" style={{ padding: 8 }}>No backtests yet — run one from the Formula Editor.</div>}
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
                {run.id.slice(0, 15)} · {run.config.start_month}→{run.config.end_month} ·{" "}
                {run.progress.status}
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
              <span className="hint">
                {selected.config.symbol} · {selected.config.start_month} → {selected.config.end_month} ·
                cash ₹{Number(selected.config.initial_cash ?? 0).toLocaleString("en-IN")}
              </span>
              {selected.config.parent_run_id && (
                <button onClick={() => onSelectRun(selected.config.parent_run_id)}>
                  ↑ parent report
                </button>
              )}
              <button onClick={showTrades} disabled={!results}>
                Show trades on chart
              </button>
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
                {tile("Profit factor", profitFactor === null ? "—" : profitFactor.toFixed(2), profitFactor === null ? undefined : profitFactor - 1)}
                {tile("Total trades", String(trades.length))}
                {tile("Positive", String(wins.length), 1)}
                {tile("Negative", String(losses.length), losses.length ? -1 : 1)}
                {tile(
                  "Win rate",
                  trades.length ? `${Math.round((wins.length / trades.length) * 100)}%` : "—",
                )}
                {tile("Final equity", `₹${Number(stats.final).toLocaleString("en-IN")}`, stats.total_pnl)}
              </div>
            )}

            {results && results.daily.length > 0 && (
              <>
                <h3>Equity curve</h3>
                <EquityChart daily={results.daily} />
              </>
            )}

            {monthlyByYear.size > 0 && (
              <>
                <h3>Monthly return distribution</h3>
                <div style={{ overflowX: "auto" }}>
                  <table className="monthly-grid">
                    <thead>
                      <tr>
                        <th />
                        {MONTH_NAMES.map((m) => (
                          <th key={m}>{m}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {[...monthlyByYear.keys()].sort().map((year) => (
                        <tr key={year}>
                          <td className="y">{year}</td>
                          {MONTH_NAMES.map((_, i) => {
                            const cell = monthlyByYear.get(year)!.get(i + 1);
                            if (!cell) return <td key={i} className="cell blank">·</td>;
                            const pct = cell.base ? (cell.pnl / cell.base) * 100 : 0;
                            const alpha = 0.15 + 0.5 * (Math.abs(cell.pnl) / maxAbsPnl);
                            const bg =
                              cell.pnl >= 0
                                ? `rgba(12,163,12,${alpha.toFixed(2)})`
                                : `rgba(208,59,59,${alpha.toFixed(2)})`;
                            return (
                              <td key={i} className="cell" style={{ background: bg }} title={inr(cell.pnl)}>
                                {pct >= 0 ? "+" : "−"}
                                {Math.abs(pct).toFixed(1)}%
                              </td>
                            );
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}

            {trades.length > 0 && (
              <>
                <h3>Trade list ({trades.length})</h3>
                <table className="trades">
                  <thead>
                    <tr>
                      <th>Month</th>
                      <th>Legs</th>
                      <th style={{ textAlign: "right" }}>Entry flow</th>
                      <th style={{ textAlign: "right" }}>Exit flow</th>
                      <th style={{ textAlign: "right" }}>P&L</th>
                    </tr>
                  </thead>
                  <tbody>
                    {trades.map((t, i) => (
                      <tr key={i}>
                        <td>{t.month}</td>
                        <td>{t.legs}</td>
                        <td className="num">{t.entry_cash_flow.toFixed(2)}</td>
                        <td className="num">{t.exit_cash_flow.toFixed(2)}</td>
                        <td className={`num ${t.realized_pnl >= 0 ? "pos" : "neg"}`}>
                          {inr(t.realized_pnl)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}

            {analysis && (
              <>
                <h3>AI analysis</h3>
                <Markdown text={analysis} />
                {pointers.length > 0 && (
                  <>
                    <h3>Improvement pointers</h3>
                    {pointers.map((p, i) => (
                      <div key={i} className="pointer-card">
                        <span className="txt">{p}</span>
                        <button
                          className="primary"
                          onClick={() =>
                            onRefine({
                              parentRunId: selected.id,
                              strategyFile: selected.config.strategy_file,
                              text: p,
                            })
                          }
                        >
                          Refine in chat →
                        </button>
                      </div>
                    ))}
                    <p className="hint">
                      A follow-up backtest launched while refining will appear nested under this
                      report.
                    </p>
                  </>
                )}
              </>
            )}
          </>
        )}
      </div>
    </div>
  );
}
