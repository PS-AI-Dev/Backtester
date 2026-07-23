import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { RunEntry, RunResults, api, fmtINR, fmtSign } from "../api";
import Chart, { dateToTime } from "../components/Chart";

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
  const cssLoss = getComputedStyle(document.documentElement).getPropertyValue("--loss-mark").trim();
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
      <div className="page-head">
        <div>
          <p className="sub" style={{ margin: "0 0 6px" }}>
            <Link to="/runs">← Runs</Link>
          </p>
          <h1>{cfg.strategy_file} · {cfg.symbol}</h1>
          <p className="sub num">
            {cfg.start_month} → {cfg.end_month} · cash {fmtINR(cfg.initial_cash)} · run {run.id}
          </p>
        </div>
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
          <Tile label="Best / worst month" value={fmtSign(Number(stats.best))}
            sub={`worst ${fmtSign(Number(stats.worst))}`} />
          <Tile label="Rejections" value={String(stats.rejections)} sub="orders rejected" />
        </div>
      )}

      <div className="card">
        <div className="card-head"><h2>Equity</h2></div>
        <Chart series={equitySeries} height={300} timeVisible={false} />
      </div>
      <div className="card">
        <div className="card-head"><h2>Drawdown</h2></div>
        <Chart series={ddSeries} height={200} timeVisible={false} />
      </div>

      <div className="card">
        <div className="card-head"><h2>P&L by year</h2></div>
        <YearlyBars yearly={results.yearly} />
      </div>

      <div className="card">
        <div className="card-head"><h2>Months</h2></div>
        <div className="table-wrap tall">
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
        <div className="card-head"><h2>Trades</h2><span className="muted">{results.trades.length} total</span></div>
        <div className="table-wrap tall">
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

function Tile({ label, value, sub, cls = "" }: {
  label: string; value: string; sub?: string; cls?: string;
}) {
  return (
    <div className="tile">
      <div className="lbl">{label}</div>
      <b className={cls}>{value}</b>
      {sub && <div className="sub">{sub}</div>}
    </div>
  );
}

/** Bar with a 4px rounded data-end and a square base at the zero line. */
function barPath(x: number, zero: number, w: number, h: number, up: boolean): string {
  const r = Math.min(4, h, w / 2);
  if (up) {
    const top = zero - h;
    return `M${x},${zero} V${top + r} Q${x},${top} ${x + r},${top} H${x + w - r} Q${x + w},${top} ${x + w},${top + r} V${zero} Z`;
  }
  const bot = zero + h;
  return `M${x},${zero} V${bot - r} Q${x},${bot} ${x + r},${bot} H${x + w - r} Q${x + w},${bot} ${x + w},${bot - r} V${zero} Z`;
}

function YearlyBars({ yearly }: { yearly: { year: string; pnl: number }[] }) {
  const W = 900, H = 220, L = 10, B = 22, T = 20;
  const vMax = Math.max(...yearly.map((y) => Math.abs(y.pnl)), 1) * 1.2;
  const zero = T + (H - T - B) / 2;
  const scale = (H - T - B) / (2 * vMax);
  const slot = (W - 2 * L) / Math.max(yearly.length, 1);
  const bw = Math.min(24, slot * 0.6);
  return (
    <div style={{ overflowX: "auto" }}>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Profit and loss by year">
        <line x1={L} x2={W - L} y1={zero} y2={zero} stroke="var(--line-strong)" strokeWidth="1" />
        {yearly.map((y, i) => {
          const h = Math.max(2, Math.abs(y.pnl) * scale);
          const up = y.pnl >= 0;
          const x = L + i * slot + (slot - bw) / 2;
          return (
            <g key={y.year}>
              <path d={barPath(x, zero, bw, h, up)} fill={up ? "var(--gain-mark)" : "var(--loss-mark)"}>
                <title>{y.year}: {fmtSign(y.pnl)}</title>
              </path>
              <text
                x={x + bw / 2} y={up ? zero - h - 7 : zero + h + 14}
                textAnchor="middle" fontSize="10.5" fill="var(--ink-2)"
                fontFamily="var(--mono)"
              >
                {fmtSign(Math.round(y.pnl / 1000))}k
              </text>
              <text
                x={x + bw / 2} y={H - 6} textAnchor="middle" fontSize="10.5"
                fill="var(--ink-3)" fontFamily="var(--mono)"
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
