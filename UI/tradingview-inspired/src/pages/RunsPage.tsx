import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { RunEntry, StrategyMeta, api, fmtINR } from "../api";
import { loadSettings } from "../settings";

export default function RunsPage() {
  const [strategies, setStrategies] = useState<StrategyMeta[]>([]);
  const [runs, setRuns] = useState<RunEntry[]>([]);
  const [launchError, setLaunchError] = useState("");

  const reload = () => api.get<RunEntry[]>("/api/runs").then(setRuns);
  useEffect(() => {
    api.get<StrategyMeta[]>("/api/strategies").then((s) => setStrategies(s.filter((x) => !x.error)));
    reload();
  }, []);

  const anyRunning = runs.some((r) => ["running", "starting"].includes(r.progress.status));
  useEffect(() => {
    if (!anyRunning) return;
    const timer = setInterval(reload, 2000);
    return () => clearInterval(timer);
  }, [anyRunning]);

  const launch = async (body: Record<string, unknown>) => {
    setLaunchError("");
    try {
      await api.post("/api/runs", body);
      reload();
    } catch (e) {
      setLaunchError(String(e));
    }
  };

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Runs</h1>
          <p className="sub">Launch backtests and review previous runs. Defaults come from Admin › Settings.</p>
        </div>
      </div>

      <LaunchForm strategies={strategies} onLaunch={launch} error={launchError} />

      <div className="card">
        <div className="card-head">
          <h2>Run history</h2>
          <span className="muted">{runs.length} run{runs.length === 1 ? "" : "s"}</span>
        </div>
        <div className="table-wrap tall">
          <table className="data">
            <thead>
              <tr>
                <th>Run</th><th>Strategy</th><th>Period</th><th>Status</th>
                <th>Progress</th><th className="r">Equity</th><th></th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => <RunRow key={r.id} run={r} onChanged={reload} />)}
              {runs.length === 0 && (
                <tr><td colSpan={7} className="empty">No runs yet — launch one above.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}

function LaunchForm({
  strategies, onLaunch, error,
}: {
  strategies: StrategyMeta[];
  onLaunch: (body: Record<string, unknown>) => void;
  error: string;
}) {
  const defaults = useMemo(loadSettings, []);
  const [file, setFile] = useState("");
  const strategy = useMemo(
    () => strategies.find((s) => s.filename === file) ?? strategies[0],
    [strategies, file],
  );
  const [params, setParams] = useState<Record<string, string>>({});
  const [symbol, setSymbol] = useState(defaults.defaultSymbol);
  const [startMonth, setStartMonth] = useState("2024-01");
  const [endMonth, setEndMonth] = useState("2024-12");
  const [cash, setCash] = useState(defaults.initialCash);
  const [costRate, setCostRate] = useState(defaults.costRate);
  const [marginRate, setMarginRate] = useState(defaults.marginRate);

  useEffect(() => {
    if (strategy) {
      setFile(strategy.filename);
      setParams(Object.fromEntries(
        (strategy.params ?? []).map((p) => [p.name, String(p.default)]),
      ));
    }
  }, [strategy]);

  if (!strategy) {
    return (
      <div className="card">
        <div className="card-head"><h2>Launch a run</h2></div>
        <div className="empty">No valid strategies — create one on the Strategies page first.</div>
      </div>
    );
  }

  const submit = () => {
    const typed: Record<string, unknown> = {};
    for (const p of strategy.params ?? []) {
      const raw = params[p.name] ?? String(p.default);
      typed[p.name] = p.type === "int" ? parseInt(raw, 10) : p.type === "float" ? parseFloat(raw) : raw;
    }
    onLaunch({
      strategy_file: strategy.filename,
      strategy_params: typed,
      symbol,
      start_month: startMonth,
      end_month: endMonth,
      initial_cash: parseFloat(cash),
      cost_rate: parseFloat(costRate),
      naked_margin_rate: parseFloat(marginRate),
    });
  };

  return (
    <div className="card">
      <div className="card-head">
        <h2>Launch a run</h2>
        <span className="muted">{strategy.description}</span>
      </div>
      <div className="row">
        <div className="field">
          <label>Strategy</label>
          <select value={strategy.filename} onChange={(e) => setFile(e.target.value)}>
            {strategies.map((s) => <option key={s.filename} value={s.filename}>{s.name}</option>)}
          </select>
        </div>
        <div className="field">
          <label>Symbol</label>
          <select value={symbol} onChange={(e) => setSymbol(e.target.value)}>
            <option>NIFTY</option><option>BANKNIFTY</option>
          </select>
        </div>
        <div className="field">
          <label>From (YYYY-MM)</label>
          <input className="num" size={8} value={startMonth} onChange={(e) => setStartMonth(e.target.value)} />
        </div>
        <div className="field">
          <label>To (YYYY-MM)</label>
          <input className="num" size={8} value={endMonth} onChange={(e) => setEndMonth(e.target.value)} />
        </div>
        <div className="field">
          <label>Initial cash</label>
          <input className="num" size={9} value={cash} onChange={(e) => setCash(e.target.value)} />
        </div>
        <div className="field">
          <label>Cost rate</label>
          <input className="num" size={6} value={costRate} onChange={(e) => setCostRate(e.target.value)} />
        </div>
        <div className="field">
          <label>Naked margin</label>
          <input className="num" size={5} value={marginRate} onChange={(e) => setMarginRate(e.target.value)} />
        </div>
        {(strategy.params ?? []).map((p) => (
          <div className="field" key={p.name}>
            <label>{p.label}</label>
            <input
              className="num" size={6}
              value={params[p.name] ?? ""}
              onChange={(e) => setParams({ ...params, [p.name]: e.target.value })}
            />
          </div>
        ))}
        <button className="btn primary" onClick={submit}>Run backtest</button>
      </div>
      {error && <p className="error" style={{ marginBottom: 0 }}>{error}</p>}
    </div>
  );
}

function RunRow({ run, onChanged }: { run: RunEntry; onChanged: () => void }) {
  const { progress } = run;
  const pct = progress.months_total
    ? Math.round(((progress.months_done ?? 0) / progress.months_total) * 100)
    : 0;
  const active = ["running", "starting"].includes(progress.status);
  return (
    <tr>
      <td className="num">
        {run.results || progress.status === "done"
          ? <Link to={`/runs/${run.id}`}>{run.id}</Link>
          : run.id}
      </td>
      <td>{run.config.strategy_file}</td>
      <td className="num">{run.config.start_month} → {run.config.end_month} · {run.config.symbol}</td>
      <td>
        <span className={`status ${progress.status}`}>{progress.status}</span>
        {progress.error && <div className="error">{progress.error}</div>}
      </td>
      <td>
        {active ? (
          <div className="row" style={{ alignItems: "center", flexWrap: "nowrap" }}>
            <div className="progressbar"><div style={{ width: `${pct}%` }} /></div>
            <span className="muted num">{progress.month ?? ""}</span>
          </div>
        ) : (
          <span className="muted num">{progress.months_done ?? 0}/{progress.months_total ?? "?"} months</span>
        )}
      </td>
      <td className="r num">{progress.equity != null ? fmtINR(progress.equity) : "—"}</td>
      <td className="r">
        {active ? (
          <button className="btn sm" onClick={() => api.post(`/api/runs/${run.id}/cancel`).then(onChanged)}>
            Cancel
          </button>
        ) : (
          <button
            className="btn sm ghost danger"
            onClick={() => confirm(`Delete run ${run.id}?`)
              && api.del(`/api/runs/${run.id}`).then(onChanged)}
          >
            Delete
          </button>
        )}
      </td>
    </tr>
  );
}
