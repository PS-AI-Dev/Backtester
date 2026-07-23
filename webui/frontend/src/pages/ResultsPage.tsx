import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { RunEntry, RunResults, api, fmtINR, fmtSign } from "../api";
import Chart, { dateToTime } from "../components/Chart";
import Markdown from "../components/Markdown";

export default function ResultsPage() {
  const { runId } = useParams();
  const [run, setRun] = useState<RunEntry | null>(null);
  const [results, setResults] = useState<RunResults | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get<RunEntry>(`/api/runs/${runId}`).then(setRun).catch((e) => setError(String(e)));
    api.get<RunResults>(`/api/runs/${runId}/results`).then(setResults).catch((e) => setError(String(e)));
  }, [runId]);

  const equitySeries = useMemo(
    () => results
      ? [{ kind: "area" as const, data: results.daily.map(([d, v]) => ({ time: dateToTime(d), value: v })) }]
      : [],
    [results],
  );
  const cssLoss = getComputedStyle(document.documentElement).getPropertyValue("--loss").trim();
  const ddSeries = useMemo(
    () => results
      ? [{
          kind: "area" as const, color: cssLoss,
          data: results.drawdown.map(([d, v]) => ({ time: dateToTime(d), value: v })),
        }]
      : [],
    [results, cssLoss],
  );

  if (error) return <p className="error">{error}</p>;
  if (!run || !results) return <p className="muted">Loading…</p>;

  const stats = results.stats;
  const cfg = run.config;

  return (
    <>
      <div>
        <Link to="/runs" className="muted">← runs</Link>
        <h2 style={{ marginTop: 6 }}>
          {cfg.strategy_file} · {cfg.symbol} · {cfg.start_month} → {cfg.end_month}
        </h2>
        <p className="muted num">
          cash {fmtINR(cfg.initial_cash)} · run {run.id}
        </p>
      </div>

      {stats && (
        <div className="tiles">
          <Tile label="Final equity" value={"₹" + fmtINR(Number(stats.final))}
            sub={`from ₹${fmtINR(Number(stats.initial))}`} />
          <Tile label="Total P&L" value={fmtSign(Number(stats.total_pnl))}
            sub={`${stats.total_return_pct}% · CAGR ${stats.cagr_pct}%`}
            cls={Number(stats.total_pnl) >= 0 ? "pos" : "neg"} />
          <Tile label="Max drawdown" value={"−" + fmtINR(Number(stats.max_dd))}
            sub={`${stats.max_dd_pct}% of peak · ${stats.trough}`} cls="neg" />
          <Tile label="Month win rate" value={`${stats.win_rate}%`}
            sub={`${stats.months_traded}/${stats.months} months traded`} />
          <Tile label="Best / worst" value={fmtSign(Number(stats.best))}
            sub={`worst ${fmtSign(Number(stats.worst))}`} />
          <Tile label="Rejections" value={String(stats.rejections)} sub="orders rejected" />
        </div>
      )}

      <div className="card">
        <h2>Equity</h2>
        <Chart series={equitySeries} height={300} timeVisible={false} />
      </div>
      <div className="card">
        <h2>Drawdown</h2>
        <Chart series={ddSeries} height={200} timeVisible={false} />
      </div>

      <div className="card">
        <h2>P&L by year</h2>
        <YearlyBars yearly={results.yearly} />
      </div>

      <AiAnalysis runId={run.id} hasStats={!!stats} />

      <div className="card">
        <h2>Months</h2>
        <div className="tablescroll">
          <table className="data">
            <thead>
              <tr>
                <th>Month</th><th>Expiry</th><th className="r">Trades</th>
                <th className="r">Rejections</th><th className="r">P&L</th><th className="r">End equity</th>
              </tr>
            </thead>
            <tbody>
              {results.monthly.map((m) => (
                <tr key={m.month}>
                  <td className="num">{m.month}</td>
                  <td className="num">{m.expiry}</td>
                  <td className="r num">{m.trades}</td>
                  <td className="r num">{m.rejections}</td>
                  <td className={`r num ${m.month_pnl >= 0 ? "pos" : "neg"}`}>{fmtSign(m.month_pnl)}</td>
                  <td className="r num">{fmtINR(m.end_equity)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card">
        <h2>Trades ({results.trades.length})</h2>
        <div className="tablescroll">
          <table className="data">
            <thead>
              <tr>
                <th>Month</th><th>Legs</th><th className="r">Entry flow</th>
                <th className="r">Exit flow</th><th className="r">Realized P&L</th>
              </tr>
            </thead>
            <tbody>
              {results.trades.map((t, i) => (
                <tr key={i}>
                  <td className="num">{t.month}</td>
                  <td>{t.legs}</td>
                  <td className="r num">{fmtINR(t.entry_cash_flow)}</td>
                  <td className="r num">{fmtINR(t.exit_cash_flow)}</td>
                  <td className={`r num ${t.realized_pnl >= 0 ? "pos" : "neg"}`}>
                    {fmtSign(t.realized_pnl)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}

function AiAnalysis({ runId, hasStats }: { runId: string; hasStats: boolean }) {
  const [markdown, setMarkdown] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    setMarkdown(null);
    api.get<{ markdown: string }>(`/api/runs/${runId}/analysis`)
      .then((r) => setMarkdown(r.markdown))
      .catch(() => { /* none generated yet */ });
  }, [runId]);

  const analyze = async () => {
    setBusy(true);
    setError("");
    try {
      const r = await api.post<{ markdown: string }>(`/api/runs/${runId}/analysis`);
      setMarkdown(r.markdown);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h2>AI analysis</h2>
        <button className="primary" onClick={analyze} disabled={busy || !hasStats}>
          {busy ? "Analyzing… (can take a minute)" : markdown ? "Re-analyze" : "Analyze this run"}
        </button>
      </div>
      {!hasStats && <p className="muted">Available once the run finishes.</p>}
      {error && <p className="error">{error}</p>}
      {markdown
        ? <Markdown text={markdown} />
        : hasStats && !busy && <p className="muted">No analysis yet — P&L drivers, risk, and next experiments, written from this run's numbers.</p>}
    </div>
  );
}

function Tile({ label, value, sub, cls = "" }: {
  label: string; value: string; sub?: string; cls?: string;
}) {
  return (
    <div className="tile">
      <div className="lbl">{label}</div>
      <b className={`num ${cls}`}>{value}</b>
      {sub && <div className="sub num">{sub}</div>}
    </div>
  );
}

function YearlyBars({ yearly }: { yearly: { year: string; pnl: number }[] }) {
  const W = 900, H = 220, L = 10, B = 22, T = 20;
  const vMax = Math.max(...yearly.map((y) => Math.abs(y.pnl)), 1) * 1.2;
  const zero = T + (H - T - B) / 2;
  const scale = (H - T - B) / (2 * vMax);
  const bw = (W - 2 * L) / yearly.length;
  return (
    <div style={{ overflowX: "auto" }}>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Profit and loss by year">
        <line x1={L} x2={W - L} y1={zero} y2={zero} stroke="var(--rule)" strokeWidth="1.5" />
        {yearly.map((y, i) => {
          const h = Math.max(2, Math.abs(y.pnl) * scale);
          const yPos = y.pnl >= 0 ? zero - h : zero;
          return (
            <g key={y.year}>
              <rect
                x={L + i * bw + bw * 0.18} y={yPos} width={bw * 0.64} height={h} rx="3"
                fill={y.pnl >= 0 ? "var(--gain)" : "var(--loss)"}
              >
                <title>{y.year}: {fmtSign(y.pnl)}</title>
              </rect>
              <text
                x={L + i * bw + bw / 2} y={y.pnl >= 0 ? yPos - 6 : yPos + h + 13}
                textAnchor="middle" fontSize="10" fill="var(--ink-3)"
                fontFamily="Consolas, monospace"
              >
                {fmtSign(Math.round(y.pnl / 1000))}k
              </text>
              <text
                x={L + i * bw + bw / 2} y={H - 6} textAnchor="middle" fontSize="10"
                fill="var(--ink-3)" fontFamily="Consolas, monospace"
              >
                {y.year}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
