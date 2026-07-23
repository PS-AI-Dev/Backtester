import { IChartApi } from "lightweight-charts";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { Candle, Contract, Coverage, DayInfo, api } from "../api";
import Chart, { ChartSeries } from "../components/Chart";
import { atr, bollinger, ema, macd, rsi, sma } from "../indicators";
import {
  Appearance, ChartPreset, CompareDef, DEFAULT_APPEARANCE, OverlayDef, PaneDef,
  loadPresets, loadSettings, savePresets,
} from "../settings";

const CANDLE_PALETTES: Record<Appearance["palette"], [string, string]> = {
  classic: ["--gain", "--loss"],
  ocean: ["--series-1", "--series-2"],
  violet: ["--series-3", "--series-4"],
};

const toClose = (candles: Candle[]) => candles.map((c) => ({ time: c.time, value: c.close }));

function overlaySeries(candles: Candle[], overlays: OverlayDef[]): ChartSeries[] {
  return overlays.flatMap((o) => {
    if (candles.length < o.period) return [];
    const color = `--series-${o.slot}`;
    if (o.type === "BB") {
      const b = bollinger(candles, o.period);
      return [
        { kind: "line" as const, data: b.upper, color, lineWidth: 1 },
        { kind: "line" as const, data: b.lower, color, lineWidth: 1 },
        { kind: "line" as const, data: b.mid, color, lineWidth: 2 },
      ];
    }
    const fn = o.type === "SMA" ? sma : ema;
    return [{ kind: "line" as const, data: fn(candles, o.period), color, lineWidth: 2 }];
  });
}

function paneSeries(candles: Candle[], pane: PaneDef): ChartSeries[] {
  if (pane.type === "RSI") return [{ kind: "line", data: rsi(candles, pane.period), color: "--accent", lineWidth: 2 }];
  if (pane.type === "ATR") return [{ kind: "line", data: atr(candles, pane.period), color: "--accent", lineWidth: 2 }];
  const m = macd(candles);
  return [
    { kind: "hist", data: m.hist },
    { kind: "line", data: m.line, color: "--accent", lineWidth: 2 },
    { kind: "line", data: m.signal, color: "--series-2", lineWidth: 1 },
  ];
}

const paneLabel = (p: PaneDef) => (p.type === "MACD" ? "MACD 12·26·9" : `${p.type} ${p.period}`);

interface Props {
  /** Seeds this window's symbol; each open chart tab starts from its own. */
  initialSymbol?: string;
  /** Reports symbol changes so the owning tab bar can label the tab. */
  onSymbolChange?: (symbol: string) => void;
}

export default function ChartPage({ initialSymbol, onSymbolChange }: Props = {}) {
  const settings = useMemo(loadSettings, []);
  const [symbol, setSymbol] = useState(initialSymbol ?? settings.defaultSymbol);
  useEffect(() => onSymbolChange?.(symbol), [symbol]); // eslint-disable-line react-hooks/exhaustive-deps
  const [coverage, setCoverage] = useState<Coverage[]>([]);
  const [month, setMonth] = useState("");
  const [days, setDays] = useState<DayInfo[]>([]);
  const [day, setDay] = useState("");
  const [bars, setBars] = useState<Candle[]>([]);
  const [contracts, setContracts] = useState<Contract[]>([]);

  const [overlays, setOverlays] = useState<OverlayDef[]>([]);
  const [panes, setPanes] = useState<PaneDef[]>([]);
  const [compare, setCompare] = useState<CompareDef | null>(null);
  const [compareData, setCompareData] = useState<Candle[]>([]);
  const [appearance, setAppearance] = useState<Appearance>(DEFAULT_APPEARANCE);
  const [presets, setPresets] = useState(loadPresets);
  const [menu, setMenu] = useState<"ind" | "cmp" | "app" | "pre" | null>(null);

  // ---- data loading -------------------------------------------------------
  useEffect(() => { api.get<Coverage[]>("/api/data/coverage").then(setCoverage); }, []);

  const months = useMemo(
    () => [...new Set(
      coverage
        .filter((c) => c.symbol === symbol && c.bar_days > 0)
        .map((c) => `${c.year}-${String(c.month).padStart(2, "0")}`),
    )].sort().reverse(),
    [coverage, symbol],
  );
  useEffect(() => {
    if (months.length && !months.includes(month)) setMonth(months[0]);
  }, [months, month]);

  useEffect(() => {
    if (!month) return;
    const [y, m] = month.split("-");
    api.get<DayInfo[]>(`/api/data/days?symbol=${symbol}&year=${y}&month=${Number(m)}`)
      .then((list) => {
        setDays(list);
        setDay((d) => (list.some((x) => x.date === d) ? d : list[list.length - 1]?.date ?? ""));
      });
  }, [symbol, month]);

  useEffect(() => {
    if (!day) { setBars([]); setContracts([]); return; }
    api.get<{ bars: Candle[]; contracts: Contract[] }>(`/api/data/day?symbol=${symbol}&on=${day}`)
      .then((p) => { setBars(p.bars); setContracts(p.contracts); });
  }, [symbol, day]);

  useEffect(() => {
    if (!compare || !day) { setCompareData([]); return; }
    api.get<Candle[]>(
      `/api/data/series?symbol=${symbol}&on=${day}&expiry=${compare.expiry}&strike=${compare.strike}&option_type=${compare.type}`,
    ).then(setCompareData).catch(() => setCompareData([]));
  }, [symbol, day, compare]);

  // ---- pane sync ----------------------------------------------------------
  const chartsRef = useRef(new Map<string, IChartApi>());
  const syncing = useRef(false);
  const makeRegister = (id: string) => (chart: IChartApi | null) => {
    if (!chart) { chartsRef.current.delete(id); return; }
    chartsRef.current.set(id, chart);
    chart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
      if (!range || syncing.current) return;
      syncing.current = true;
      for (const [, c] of chartsRef.current) {
        if (c !== chart) c.timeScale().setVisibleLogicalRange(range);
      }
      syncing.current = false;
    });
  };
  /* eslint-disable react-hooks/exhaustive-deps */
  const regMain = useCallback(makeRegister("main"), []);
  const regRSI = useCallback(makeRegister("RSI"), []);
  const regMACD = useCallback(makeRegister("MACD"), []);
  const regATR = useCallback(makeRegister("ATR"), []);
  /* eslint-enable react-hooks/exhaustive-deps */
  const registrars = { RSI: regRSI, MACD: regMACD, ATR: regATR };

  // ---- series -------------------------------------------------------------
  const [up, down] = CANDLE_PALETTES[appearance.palette];
  const mainSeries = useMemo<ChartSeries[]>(() => {
    const s: ChartSeries[] = [];
    if (appearance.style === "candles") s.push({ kind: "candles", data: bars, up, down });
    else if (appearance.style === "bars") s.push({ kind: "bars", data: bars, up, down });
    else if (appearance.style === "line") s.push({ kind: "line", data: toClose(bars), color: "--accent" });
    else s.push({ kind: "area", data: toClose(bars), color: "--accent" });
    s.push(...overlaySeries(bars, overlays));
    if (compare && compareData.length) {
      s.push({
        kind: "line", data: toClose(compareData),
        color: `--series-${compare.slot}`, priceScaleId: "left", lineWidth: 2,
      });
    }
    return s;
  }, [bars, overlays, compare, compareData, appearance.style, up, down]);

  // ---- slots & mutations ----------------------------------------------------
  const usedSlots = [...overlays.map((o) => o.slot), ...(compare ? [compare.slot] : [])];
  const freeSlot = () => [1, 2, 3, 4].find((s) => !usedSlots.includes(s));

  const addOverlay = (type: OverlayDef["type"], period: number) => {
    const slot = freeSlot();
    if (!slot || !Number.isFinite(period) || period < 2) return;
    setOverlays([...overlays, { id: Date.now(), type, period, slot }]);
  };
  const togglePane = (type: PaneDef["type"], period: number) => {
    setPanes((p) => p.some((x) => x.type === type)
      ? p.filter((x) => x.type !== type)
      : [...p, { type, period }]);
  };
  const setCompareContract = (expiry: string, type: string, strike: number) => {
    const slot = compare?.slot ?? freeSlot();
    if (!slot) return;
    setCompare({ expiry, type, strike, slot });
  };

  const applyPreset = (p: ChartPreset) => {
    setOverlays(p.overlays);
    setPanes(p.panes);
    setCompare(p.compare);
    setAppearance(p.appearance);
    setMenu(null);
  };
  const saveCurrentPreset = () => {
    const name = prompt("Preset name:");
    if (!name) return;
    const next = { ...presets, [name]: { overlays, panes, compare, appearance } };
    setPresets(next);
    savePresets(next);
  };
  const deletePreset = (name: string) => {
    const next = { ...presets };
    delete next[name];
    setPresets(next);
    savePresets(next);
  };

  const expiries = useMemo(() => [...new Set(contracts.map((c) => c.expiry))], [contracts]);

  return (
    <div className="ws">
      <Toolbar
        symbol={symbol} setSymbol={(s) => { setSymbol(s); setMonth(""); }}
        months={months} month={month} setMonth={setMonth}
        days={days} day={day} setDay={setDay}
        menu={menu} setMenu={setMenu}
        overlays={overlays} addOverlay={addOverlay}
        panes={panes} togglePane={togglePane}
        expiries={expiries} contracts={contracts}
        compare={compare} setCompareContract={setCompareContract} clearCompare={() => setCompare(null)}
        appearance={appearance} setAppearance={setAppearance}
        presets={presets} applyPreset={applyPreset} savePreset={saveCurrentPreset} deletePreset={deletePreset}
      />

      <div className="legendbar">
        <span className="ind-chip static">
          <span className="swatch" style={{ background: `var(${up})` }} />
          {symbol} · {day || "—"} · 1m
        </span>
        {compare && (
          <span className="ind-chip">
            <span className="swatch" style={{ background: `var(--series-${compare.slot})` }} />
            {compare.strike} {compare.type} {compare.expiry}
            {compareData.length === 0 && <span className="muted">(no data)</span>}
            <button title="remove compare" onClick={() => setCompare(null)}>×</button>
          </span>
        )}
        {overlays.map((o) => (
          <span className="ind-chip" key={o.id}>
            <span className="swatch" style={{ background: `var(--series-${o.slot})` }} />
            {o.type} {o.period}
            <button title="remove" onClick={() => setOverlays(overlays.filter((x) => x.id !== o.id))}>×</button>
          </span>
        ))}
        {panes.map((p) => (
          <span className="ind-chip" key={p.type}>
            <span className="swatch" style={{ background: "var(--accent)" }} />
            {paneLabel(p)}
            <button title="remove" onClick={() => setPanes(panes.filter((x) => x.type !== p.type))}>×</button>
          </span>
        ))}
      </div>

      <div className="panes">
        <div className="pane main">
          <div className="chartfill">
            {bars.length > 0 ? (
              <Chart
                series={mainSeries} fill grid={appearance.grid} scaleMode={appearance.scale}
                timeAxis={panes.length === 0} onReady={regMain}
              />
            ) : (
              <div className="empty" style={{ paddingTop: 80 }}>
                {coverage.length === 0
                  ? "No data in the store yet — ingest some from the Admin › Data page."
                  : "Loading…"}
              </div>
            )}
          </div>
        </div>
        {panes.map((p, i) => (
          <div className="pane sub" key={p.type}>
            <span className="pane-tag">
              {paneLabel(p)}
              <button title="remove" onClick={() => setPanes(panes.filter((x) => x.type !== p.type))}>×</button>
            </span>
            <div className="chartfill">
              <Chart
                series={paneSeries(bars, p)} fill grid={appearance.grid}
                timeAxis={i === panes.length - 1} onReady={registrars[p.type]}
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

// ---- toolbar ---------------------------------------------------------------

function Toolbar(props: {
  symbol: string; setSymbol: (s: string) => void;
  months: string[]; month: string; setMonth: (m: string) => void;
  days: DayInfo[]; day: string; setDay: (d: string) => void;
  menu: "ind" | "cmp" | "app" | "pre" | null; setMenu: (m: "ind" | "cmp" | "app" | "pre" | null) => void;
  overlays: OverlayDef[]; addOverlay: (t: OverlayDef["type"], p: number) => void;
  panes: PaneDef[]; togglePane: (t: PaneDef["type"], p: number) => void;
  expiries: string[]; contracts: Contract[];
  compare: CompareDef | null;
  setCompareContract: (e: string, t: string, s: number) => void; clearCompare: () => void;
  appearance: Appearance; setAppearance: (a: Appearance) => void;
  presets: Record<string, ChartPreset>;
  applyPreset: (p: ChartPreset) => void; savePreset: () => void; deletePreset: (n: string) => void;
}) {
  const {
    symbol, setSymbol, months, month, setMonth, days, day, setDay, menu, setMenu,
    overlays, addOverlay, panes, togglePane, expiries, contracts,
    compare, setCompareContract, clearCompare, appearance, setAppearance,
    presets, applyPreset, savePreset, deletePreset,
  } = props;

  const toggle = (m: NonNullable<typeof menu>) => setMenu(menu === m ? null : m);

  const [ovType, setOvType] = useState<OverlayDef["type"]>("SMA");
  const [ovPeriod, setOvPeriod] = useState("20");
  const [cmpExpiry, setCmpExpiry] = useState("");
  const [cmpType, setCmpType] = useState("CE");
  const [cmpStrike, setCmpStrike] = useState("");

  const expiry = cmpExpiry || expiries[0] || "";
  const strikes = useMemo(
    () => contracts
      .filter((c) => c.expiry === expiry && c.type === cmpType)
      .map((c) => c.strike)
      .sort((a, b) => a - b),
    [contracts, expiry, cmpType],
  );

  const seg = <K extends string>(value: K, options: [K, string][], onPick: (k: K) => void) => (
    <span className="seg">
      {options.map(([k, label]) => (
        <button key={k} className={value === k ? "on" : ""} onClick={() => onPick(k)}>{label}</button>
      ))}
    </span>
  );

  return (
    <div className="toolbar">
      <select value={symbol} onChange={(e) => setSymbol(e.target.value)}>
        <option>NIFTY</option><option>BANKNIFTY</option>
      </select>
      <select value={month} onChange={(e) => setMonth(e.target.value)}>
        {months.map((m) => <option key={m}>{m}</option>)}
      </select>
      <select value={day} onChange={(e) => setDay(e.target.value)}>
        {days.map((d) => <option key={d.date} value={d.date}>{d.date.slice(8)}{d.has_options ? "" : " ·"}</option>)}
      </select>
      <span className="sep" />

      <span className="tb-group">
        <button className={`tb-btn ${menu === "ind" ? "open" : ""}`} onClick={() => toggle("ind")}>
          ƒ Indicators
        </button>
        {menu === "ind" && (
          <div className="menu">
            <h3>Overlays</h3>
            <div className="mrow">
              <select value={ovType} onChange={(e) => setOvType(e.target.value as OverlayDef["type"])}>
                <option value="SMA">SMA</option>
                <option value="EMA">EMA</option>
                <option value="BB">Bollinger</option>
              </select>
              <input className="per num" value={ovPeriod} onChange={(e) => setOvPeriod(e.target.value)} />
              <button
                className="btn sm primary"
                disabled={overlays.length + (compare ? 1 : 0) >= 4}
                onClick={() => addOverlay(ovType, parseInt(ovPeriod, 10))}
              >Add</button>
            </div>
            <h3>Panes</h3>
            {(["RSI", "MACD", "ATR"] as const).map((t) => (
              <label className="check" key={t}>
                <input
                  type="checkbox"
                  checked={panes.some((p) => p.type === t)}
                  onChange={() => togglePane(t, 14)}
                />
                {t === "MACD" ? "MACD (12·26·9)" : `${t} (14)`}
              </label>
            ))}
            <p className="muted" style={{ margin: 0 }}>VWAP needs volume data — not available yet.</p>
          </div>
        )}
      </span>

      <span className="tb-group">
        <button className={`tb-btn ${menu === "cmp" ? "open" : ""}`} onClick={() => toggle("cmp")}>
          ⊕ Compare
        </button>
        {menu === "cmp" && (
          <div className="menu">
            <h3>Overlay an option contract</h3>
            <div className="mrow">
              <select value={expiry} onChange={(e) => { setCmpExpiry(e.target.value); setCmpStrike(""); }}>
                {expiries.map((x) => <option key={x}>{x}</option>)}
              </select>
              <select value={cmpType} onChange={(e) => { setCmpType(e.target.value); setCmpStrike(""); }}>
                <option>CE</option><option>PE</option>
              </select>
            </div>
            <div className="mrow">
              <select value={cmpStrike} onChange={(e) => setCmpStrike(e.target.value)}>
                <option value="">strike…</option>
                {strikes.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
              <button
                className="btn sm primary" disabled={!cmpStrike || !expiry}
                onClick={() => setCompareContract(expiry, cmpType, Number(cmpStrike))}
              >Set</button>
              {compare && <button className="btn sm" onClick={clearCompare}>Remove</button>}
            </div>
            <p className="muted" style={{ margin: 0 }}>Drawn on the left price scale.</p>
          </div>
        )}
      </span>

      <span className="tb-group">
        <button className={`tb-btn ${menu === "app" ? "open" : ""}`} onClick={() => toggle("app")}>
          ✦ Appearance
        </button>
        {menu === "app" && (
          <div className="menu">
            <h3>Style</h3>
            {seg(appearance.style, [["candles", "Candles"], ["bars", "Bars"], ["line", "Line"], ["area", "Area"]],
              (style) => setAppearance({ ...appearance, style }))}
            <h3>Candle colors</h3>
            {seg(appearance.palette, [["classic", "Classic"], ["ocean", "Ocean"], ["violet", "Violet"]],
              (palette) => setAppearance({ ...appearance, palette }))}
            <h3>Scale</h3>
            {seg(appearance.scale, [["normal", "Linear"], ["log", "Log"], ["percent", "%"]],
              (scale) => setAppearance({ ...appearance, scale }))}
            <label className="check">
              <input
                type="checkbox" checked={appearance.grid}
                onChange={() => setAppearance({ ...appearance, grid: !appearance.grid })}
              />
              Gridlines
            </label>
          </div>
        )}
      </span>

      <span className="spacer" />

      <span className="tb-group">
        <button className={`tb-btn ${menu === "pre" ? "open" : ""}`} onClick={() => toggle("pre")}>
          ▤ Layouts
        </button>
        {menu === "pre" && (
          <div className="menu" style={{ left: "auto", right: 0 }}>
            <h3>Saved layouts</h3>
            {Object.entries(presets).map(([name, p]) => (
              <div className="mrow" key={name}>
                <span>{name}</span>
                <button className="btn sm" onClick={() => applyPreset(p)}>Load</button>
                <button className="btn sm ghost danger" onClick={() => deletePreset(name)}>✕</button>
              </div>
            ))}
            {Object.keys(presets).length === 0 && <p className="muted" style={{ margin: 0 }}>Nothing saved yet.</p>}
            <button className="btn sm primary" onClick={savePreset}>Save current layout…</button>
          </div>
        )}
      </span>
    </div>
  );
}
