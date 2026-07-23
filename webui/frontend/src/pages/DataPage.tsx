import { useEffect, useMemo, useState } from "react";

import { Candle, Contract, Coverage, DayInfo, api } from "../api";
import Chart from "../components/Chart";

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
      <div className="card">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <h2>Data coverage</h2>
          <div className="field">
            <label>Symbol</label>
            <select value={symbol} onChange={(e) => { setSymbol(e.target.value); setMonth(null); }}>
              <option>NIFTY</option>
              <option>BANKNIFTY</option>
            </select>
          </div>
        </div>
        <p className="muted">
          Each cell: option day-files / index trading days in the store. Amber means option days
          are missing for days the index traded; click a month to drill in.
        </p>
        <div style={{ overflowX: "auto" }}>
          <table className="covgrid">
            <thead>
              <tr><th></th>{MONTHS.map((m) => <th key={m}>{m}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map(({ year, cells }) => (
                <tr key={year}>
                  <th className="num">{year}</th>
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
                          className="num"
                          onClick={() => setMonth({ year, month: i + 1 })}
                          disabled={!cell}
                        >
                          {cell ? `${cell.option_days}/${cell.bar_days}` : "–"}
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {month && (
          <div style={{ marginTop: 14 }}>
            <h3>{MONTHS[month.month - 1]} {month.year}</h3>
            <div className="daychips" style={{ marginTop: 8 }}>
              {days.map((d) => (
                <button
                  key={d.date}
                  className={`num ${day === d.date ? "sel" : ""} ${d.has_options ? "" : "noopt"}`}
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

function DayView({ symbol, day }: { symbol: string; day: string }) {
  const [bars, setBars] = useState<Candle[]>([]);
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [expiry, setExpiry] = useState("");
  const [optType, setOptType] = useState("CE");
  const [strike, setStrike] = useState<number | null>(null);
  const [series, setSeries] = useState<Candle[]>([]);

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

  const indexSeries = useMemo(() => [{ kind: "candles" as const, data: bars }], [bars]);
  const optionSeries = useMemo(() => [{ kind: "candles" as const, data: series }], [series]);

  return (
    <div className="card">
      <h2>{symbol} · {day}</h2>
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
          <p className="muted" style={{ margin: "10px 0 4px" }}>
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
      <h2>Add data</h2>
      <div
        className={`dropzone ${drag ? "drag" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); ingest([...e.dataTransfer.files]); }}
      >
        {busy ? "Ingesting…" : "Drop daily option CSVs or monthly index TXTs here, or "}
        {!busy && (
          <label style={{ textTransform: "none", fontSize: "inherit", letterSpacing: 0 }}>
            <u style={{ cursor: "pointer" }}>browse</u>
            <input
              type="file" multiple style={{ display: "none" }}
              onChange={(e) => ingest([...(e.target.files ?? [])])}
            />
          </label>
        )}
      </div>
      <div className="row" style={{ marginTop: 10 }}>
        <button onClick={rescan} disabled={busy}>Rescan archive folders</button>
        <span className="muted">
          ingests any archive file not yet in the store (new months you copied in bulk)
        </span>
      </div>
      {report && (
        <pre className="muted" style={{ marginTop: 10, whiteSpace: "pre-wrap" }}>
          {JSON.stringify(report, null, 2)}
        </pre>
      )}
    </div>
  );
}
