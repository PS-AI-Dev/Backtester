import { useEffect, useMemo, useState } from "react";

import { Candle, Contract, Coverage, DayInfo, api } from "../api";
import Chart from "../components/Chart";
import { bollinger, ema, sma } from "../indicators";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export default function DataPage() {
  const [symbol, setSymbol] = useState("NIFTY");
  const [coverage, setCoverage] = useState<Coverage[]>([]);
  const [month, setMonth] = useState<{ year: number; month: number } | null>(null);
  const [days, setDays] = useState<DayInfo[]>([]);
  const [day, setDay] = useState<string | null>(null);

  const reload = () => api.get<Coverage[]>("/api/data/coverage").then(setCoverage);
  useEffect(() => { reload(); }, []);
  useEffect(() => {
    setDay(null);
    if (month) {
      api
        .get<DayInfo[]>(`/api/data/days?symbol=${symbol}&year=${month.year}&month=${month.month}`)
        .then(setDays);
    } else setDays([]);
  }, [symbol, month]);

  const rows = useMemo(() => {
    const bySymbol = coverage.filter((c) => c.symbol === symbol);
    const years = [...new Set(bySymbol.map((c) => c.year))].sort((a, b) => b - a);
    return years.map((year) => ({
      year,
      cells: MONTHS.map((_, i) => bySymbol.find((c) => c.year === year && c.month === i + 1)),
    }));
  }, [coverage, symbol]);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Data</h1>
          <p className="sub">Coverage of the local market-data store — option day-files vs index trading days.</p>
        </div>
        <div className="field">
          <label>Symbol</label>
          <select value={symbol} onChange={(e) => { setSymbol(e.target.value); setMonth(null); }}>
            <option>NIFTY</option>
            <option>BANKNIFTY</option>
          </select>
        </div>
      </div>

      <div className="card">
        <div className="card-head">
          <h2>Coverage by month</h2>
          <div className="legend">
            <span className="key"><span className="swatch" style={{ background: "var(--accent-soft)", boxShadow: "inset 0 0 0 1px var(--accent)" }} /> complete</span>
            <span className="key"><span className="swatch" style={{ background: "var(--warn-soft)", boxShadow: "inset 0 0 0 1px var(--warn-mark)" }} /> option days missing</span>
            <span className="key"><span className="swatch" style={{ background: "var(--card-2)" }} /> no data</span>
          </div>
        </div>
        <div style={{ overflowX: "auto" }}>
          <table className="covgrid">
            <thead>
              <tr><th></th>{MONTHS.map((m) => <th key={m}>{m}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map(({ year, cells }) => (
                <tr key={year}>
                  <th>{year}</th>
                  {cells.map((cell, i) => {
                    const cls = !cell || (cell.option_days === 0 && cell.bar_days === 0)
                      ? "cov-none"
                      : cell.option_days >= cell.bar_days && cell.bar_days > 0
                        ? "cov-full"
                        : "cov-partial";
                    const selected = month?.year === year && month.month === i + 1;
                    return (
                      <td key={i} className={`cell ${cls} ${selected ? "cov-selected" : ""}`}>
                        <button
                          onClick={() => setMonth({ year, month: i + 1 })}
                          disabled={!cell}
                          title={cell ? `${MONTHS[i]} ${year}: ${cell.option_days} option days / ${cell.bar_days} index days` : "no data"}
                        >
                          {cell ? `${cell.option_days}/${cell.bar_days}` : "–"}
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
              {rows.length === 0 && (
                <tr><td colSpan={13} className="empty">No data ingested yet for {symbol}.</td></tr>
              )}
            </tbody>
          </table>
        </div>
        {month && (
          <div style={{ marginTop: 16 }}>
            <h3 style={{ marginBottom: 10 }}>{MONTHS[month.month - 1]} {month.year}</h3>
            <div className="daychips">
              {days.map((d) => (
                <button
                  key={d.date}
                  className={`${day === d.date ? "sel" : ""} ${d.has_options ? "" : "noopt"}`}
                  title={d.has_options ? "" : "no option data this day"}
                  onClick={() => setDay(d.date)}
                >
                  {d.date.slice(8)}
                </button>
              ))}
              {days.length === 0 && <span className="muted">no index bars this month</span>}
            </div>
          </div>
        )}
      </div>

      {day && <DayView symbol={symbol} day={day} />}
      <UploadPanel onIngested={reload} />
    </>
  );
}

type IndicatorType = "SMA" | "EMA" | "BB";
type Indicator = { id: number; type: IndicatorType; period: number; slot: number };

/** Overlay line series for the active indicators, colored by their fixed slot. */
function overlays(candles: Candle[], inds: Indicator[]) {
  return inds.flatMap((ind) => {
    if (candles.length < ind.period) return [];
    const color = `--series-${ind.slot}`;
    if (ind.type === "BB") {
      const b = bollinger(candles, ind.period);
      return [
        { kind: "line" as const, data: b.upper, color, lineWidth: 1 },
        { kind: "line" as const, data: b.lower, color, lineWidth: 1 },
        { kind: "line" as const, data: b.mid, color, lineWidth: 2 },
      ];
    }
    const fn = ind.type === "SMA" ? sma : ema;
    return [{ kind: "line" as const, data: fn(candles, ind.period), color, lineWidth: 2 }];
  });
}

function IndicatorBar({ inds, onChange }: {
  inds: Indicator[];
  onChange: (inds: Indicator[]) => void;
}) {
  const [type, setType] = useState<IndicatorType>("SMA");
  const [period, setPeriod] = useState("20");

  const add = () => {
    const p = parseInt(period, 10);
    const slot = [1, 2, 3, 4].find((s) => !inds.some((x) => x.slot === s));
    if (!Number.isFinite(p) || p < 2 || !slot) return;
    onChange([...inds, { id: Date.now(), type, period: p, slot }]);
  };

  return (
    <div className="indbar">
      <span className="muted">Indicators</span>
      {inds.map((ind) => (
        <span className="ind-chip" key={ind.id}>
          <span className="swatch" style={{ background: `var(--series-${ind.slot})` }} />
          {ind.type} {ind.period}
          <button
            title={`remove ${ind.type} ${ind.period}`}
            onClick={() => onChange(inds.filter((x) => x.id !== ind.id))}
          >×</button>
        </span>
      ))}
      <select value={type} onChange={(e) => setType(e.target.value as IndicatorType)}>
        <option value="SMA">SMA</option>
        <option value="EMA">EMA</option>
        <option value="BB">Bollinger</option>
      </select>
      <input
        className="num" style={{ width: 56 }} title="period (bars)"
        value={period} onChange={(e) => setPeriod(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && add()}
      />
      <button className="btn sm" onClick={add} disabled={inds.length >= 4}>Add</button>
    </div>
  );
}

function DayView({ symbol, day }: { symbol: string; day: string }) {
  const [bars, setBars] = useState<Candle[]>([]);
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [expiry, setExpiry] = useState("");
  const [optType, setOptType] = useState("CE");
  const [strike, setStrike] = useState<number | null>(null);
  const [series, setSeries] = useState<Candle[]>([]);
  const [inds, setInds] = useState<Indicator[]>([]);

  useEffect(() => {
    api.get<{ bars: Candle[]; contracts: Contract[] }>(
      `/api/data/day?symbol=${symbol}&on=${day}`,
    ).then((payload) => {
      setBars(payload.bars);
      setContracts(payload.contracts);
      const expiries = [...new Set(payload.contracts.map((c) => c.expiry))];
      setExpiry(expiries[0] ?? "");
      setStrike(null);
      setSeries([]);
    });
  }, [symbol, day]);

  const expiries = useMemo(() => [...new Set(contracts.map((c) => c.expiry))], [contracts]);
  const strikes = useMemo(
    () =>
      contracts
        .filter((c) => c.expiry === expiry && c.type === optType)
        .map((c) => c.strike)
        .sort((a, b) => a - b),
    [contracts, expiry, optType],
  );

  useEffect(() => {
    if (strike === null || !expiry) { setSeries([]); return; }
    api.get<Candle[]>(
      `/api/data/series?symbol=${symbol}&on=${day}&expiry=${expiry}&strike=${strike}&option_type=${optType}`,
    ).then(setSeries);
  }, [symbol, day, expiry, strike, optType]);

  const indexSeries = useMemo(
    () => [{ kind: "candles" as const, data: bars }, ...overlays(bars, inds)],
    [bars, inds],
  );
  const optionSeries = useMemo(
    () => [{ kind: "candles" as const, data: series }, ...overlays(series, inds)],
    [series, inds],
  );

  return (
    <div className="card">
      <div className="card-head">
        <h2>{symbol} · <span className="num">{day}</span></h2>
        <span className="muted">1-minute index bars</span>
      </div>
      <IndicatorBar inds={inds} onChange={setInds} />
      <Chart series={indexSeries} height={300} />
      <div className="row" style={{ marginTop: 16 }}>
        <div className="field">
          <label>Expiry</label>
          <select value={expiry} onChange={(e) => { setExpiry(e.target.value); setStrike(null); }}>
            {expiries.map((x) => <option key={x}>{x}</option>)}
          </select>
        </div>
        <div className="field">
          <label>Type</label>
          <select value={optType} onChange={(e) => { setOptType(e.target.value); setStrike(null); }}>
            <option>CE</option>
            <option>PE</option>
          </select>
        </div>
        <div className="field">
          <label>Strike ({strikes.length} traded)</label>
          <select
            value={strike ?? ""}
            onChange={(e) => setStrike(e.target.value === "" ? null : Number(e.target.value))}
          >
            <option value="">— pick —</option>
            {strikes.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
      </div>
      {series.length > 0 && strike !== null && (
        <>
          <p className="muted" style={{ margin: "12px 0 6px" }}>
            {symbol} {expiry} {strike} {optType} — {series.length} traded minutes
          </p>
          <Chart series={optionSeries} height={240} />
        </>
      )}
    </div>
  );
}

function UploadPanel({ onIngested }: { onIngested: () => void }) {
  const [drag, setDrag] = useState(false);
  const [busy, setBusy] = useState(false);
  const [report, setReport] = useState<Record<string, unknown>[] | null>(null);

  const ingest = async (files: File[]) => {
    if (!files.length) return;
    setBusy(true);
    try {
      setReport(await api.upload("/api/ingest/upload", files));
      onIngested();
    } finally {
      setBusy(false);
    }
  };

  const rescan = async () => {
    setBusy(true);
    try {
      const result = await api.post<Record<string, unknown>>("/api/ingest/rescan");
      setReport([result]);
      onIngested();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card">
      <div className="card-head">
        <h2>Add data</h2>
        <button className="btn sm" onClick={rescan} disabled={busy}>Rescan archive folders</button>
      </div>
      <div
        className={`dropzone ${drag ? "drag" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); ingest([...e.dataTransfer.files]); }}
      >
        {busy ? "Ingesting…" : <>Drop daily option CSVs or monthly index TXTs here, or{" "}
          <label>
            <u>browse</u>
            <input
              type="file" multiple style={{ display: "none" }}
              onChange={(e) => ingest([...(e.target.files ?? [])])}
            />
          </label>
        </>}
      </div>
      <p className="muted" style={{ marginTop: 10, marginBottom: 0 }}>
        Rescan ingests any archive file not yet in the store (new months you copied in bulk).
      </p>
      {report && (
        <pre className="muted" style={{ marginTop: 10, whiteSpace: "pre-wrap" }}>
          {JSON.stringify(report, null, 2)}
        </pre>
      )}
    </div>
  );
}
