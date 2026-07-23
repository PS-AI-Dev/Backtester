import {
  CandlestickSeries,
  createChart,
  createSeriesMarkers,
  HistogramSeries,
  LineSeries,
  LineStyle,
  type CandlestickData,
  type IChartApi,
  type ISeriesApi,
  type SeriesMarker,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useRef, useState } from "react";

import { api } from "../api";
import { defaultParams, getDefinition } from "../indicators/registry";
import IndicatorBar from "./IndicatorBar";
import type { Bar, Indicator, SymbolInfo, Tf, TradeOverlay } from "../types";

const UP = "#0ca30c";
const DOWN = "#d03b3b";
const FIT_CANDLES = 100;
const TFS: Tf[] = ["1m", "5m", "15m", "1h", "1D"];
// How far back each timeframe looks from the end of coverage.
const SPAN_DAYS: Record<Tf, number | null> = { "1m": 7, "5m": 31, "15m": 92, "1h": 365, "1D": null };

// Bars come back in server-local epoch; the chart renders UTC. Shift so the
// displayed clock matches exchange time (backend and browser share a machine).
const TZ_SHIFT = -new Date().getTimezoneOffset() * 60;
const shift = (t: number) => (t + TZ_SHIFT) as UTCTimestamp;

const iso = (d: Date) => d.toISOString().slice(0, 10);

function rangeFor(tf: Tf, info: SymbolInfo): { start: string; end: string } {
  const [ly, lm] = info.lastMonth.split("-").map(Number);
  const end = new Date(Date.UTC(ly, lm, 0)); // last day of last covered month
  const span = SPAN_DAYS[tf];
  if (span === null) return { start: `${info.firstMonth}-01`, end: iso(end) };
  const start = new Date(end.getTime() - span * 86400_000);
  return { start: iso(start), end: iso(end) };
}

interface Props {
  symbol: string;
  tf: Tf;
  indicators: Indicator[];
  info: SymbolInfo | undefined;
  symbols: SymbolInfo[];
  overlay: TradeOverlay | null;
  onUpdate: (patch: Partial<{ symbol: string; tf: Tf; indicators: Indicator[] }>) => void;
}

export default function ChartPanel({ symbol, tf, indicators, info, symbols, overlay, onUpdate }: Props) {
  const hostRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const [bars, setBars] = useState<Bar[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ohlc, setOhlc] = useState<CandlestickData<Time> | null>(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!info) {
      setBars([]);
      return;
    }
    const { start, end } = rangeFor(tf, info);
    let stale = false;
    setLoading(true);
    setError(null);
    api
      .bars(symbol, start, end, tf)
      .then((rows) => !stale && setBars(rows))
      .catch((e) => !stale && setError(String(e.message ?? e)))
      .finally(() => !stale && setLoading(false));
    return () => {
      stale = true;
    };
  }, [symbol, tf, info]);

  useEffect(() => {
    const el = hostRef.current;
    if (!el || !bars.length) return;

    const chart = createChart(el, {
      autoSize: true,
      layout: {
        background: { color: "#1a1a19" },
        textColor: "#898781",
        panes: { separatorColor: "#2c2c2a", separatorHoverColor: "#383835" },
      },
      grid: { vertLines: { color: "#2c2c2a" }, horzLines: { color: "#2c2c2a" } },
      timeScale: { timeVisible: tf !== "1D", secondsVisible: false, borderColor: "#383835" },
      rightPriceScale: { borderColor: "#383835" },
    });

    const candles = chart.addSeries(CandlestickSeries, {
      upColor: UP,
      downColor: DOWN,
      wickUpColor: UP,
      wickDownColor: DOWN,
      borderVisible: false,
    });
    const data: CandlestickData<Time>[] = bars.map((b) => ({
      time: shift(b.time),
      open: b.open,
      high: b.high,
      low: b.low,
      close: b.close,
    }));
    candles.setData(data);
    setOhlc(data[data.length - 1] ?? null);

    let nextPane = 1;
    for (const ind of indicators) {
      const def = getDefinition(ind.kind);
      if (!def) continue;
      const params = { ...defaultParams(def), ...ind.params };
      let outputs: Record<string, (number | null)[]>;
      try {
        outputs = def.compute(bars, params);
      } catch {
        continue; // a broken custom indicator shouldn't take the whole chart down
      }
      const pane = def.pane === "overlay" ? 0 : nextPane++;
      let anchor: ISeriesApi<"Line"> | undefined;
      for (const spec of def.outputs) {
        const style = ind.overrides?.[spec.name];
        const color = style?.color ?? spec.color;
        const values = outputs[spec.name] ?? [];
        if (spec.type === "histogram") {
          const series = chart.addSeries(HistogramSeries, { priceLineVisible: false, lastValueVisible: false }, pane);
          series.setData(
            bars
              .map((b, i) => ({ time: shift(b.time), value: values[i], color: (values[i] ?? 0) >= 0 ? "rgba(12,163,12,0.6)" : "rgba(208,59,59,0.6)" }))
              .filter((p): p is { time: UTCTimestamp; value: number; color: string } => p.value != null),
          );
        } else {
          const series = chart.addSeries(
            LineSeries,
            {
              color,
              lineWidth: (style?.lineWidth ?? spec.lineWidth ?? 2) as 1 | 2 | 3 | 4,
              lineStyle: spec.dashed ? LineStyle.Dashed : LineStyle.Solid,
              priceLineVisible: false,
              lastValueVisible: pane === 0,
            },
            pane,
          );
          series.setData(
            bars
              .map((b, i) => ({ time: shift(b.time), value: values[i] }))
              .filter((p): p is { time: UTCTimestamp; value: number } => p.value != null),
          );
          anchor = series;
        }
      }
      if (def.referenceLines && anchor) {
        for (const level of def.referenceLines) {
          anchor.createPriceLine({
            price: level,
            color: "#383835",
            lineWidth: 1,
            lineStyle: LineStyle.Dashed,
            axisLabelVisible: false,
            title: "",
          });
        }
      }
    }
    chart.panes().forEach((pane, i) => {
      if (i > 0) pane.setHeight(110);
    });

    chart.subscribeCrosshairMove((param) => {
      const point = param.seriesData.get(candles as ISeriesApi<"Candlestick">) as
        | CandlestickData<Time>
        | undefined;
      setOhlc(point ?? data[data.length - 1] ?? null);
    });

    // Trade markers from a backtest report (daily view only — markers sit on expiry days).
    if (overlay && overlay.symbol === symbol && tf === "1D") {
      const markers: SeriesMarker<Time>[] = overlay.markers.map((m) => ({
        time: (Date.UTC(+m.date.slice(0, 4), +m.date.slice(5, 7) - 1, +m.date.slice(8, 10)) /
          1000) as UTCTimestamp,
        position: m.pnl >= 0 ? "aboveBar" : "belowBar",
        color: m.pnl >= 0 ? UP : DOWN,
        shape: m.pnl >= 0 ? "arrowUp" : "arrowDown",
        text: m.label,
      }));
      createSeriesMarkers(candles, markers);
    }

    chart.timeScale().fitContent();
    chartRef.current = chart;
    return () => {
      chartRef.current = null;
      chart.remove();
    };
  }, [bars, indicators, symbol, tf, overlay]);

  const submitSymbol = () => {
    const next = query.trim().toUpperCase();
    if (next) onUpdate({ symbol: next });
    setQuery("");
  };

  const fitLastCandles = (n: number) => {
    if (!bars.length) return;
    const to = bars.length - 1;
    chartRef.current?.timeScale().setVisibleLogicalRange({ from: Math.max(0, to - n + 1), to });
  };

  const fmt = (v: number) => v.toFixed(2);
  return (
    <div className="chart-area">
      <div className="chart-toolbar">
        <span className="sym">{symbol}</span>
        <input
          className="sym-input"
          list="hi-symbols"
          placeholder="Search ticker…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submitSymbol()}
        />
        <datalist id="hi-symbols">
          {symbols.map((s) => (
            <option key={s.symbol} value={s.symbol} />
          ))}
        </datalist>
        <button onClick={submitSymbol}>Load</button>
        <span className="sep" />
        {TFS.map((t) => (
          <button key={t} className={t === tf ? "active" : ""} onClick={() => onUpdate({ tf: t })}>
            {t}
          </button>
        ))}
        <span className="sep" />
        <IndicatorBar indicators={indicators} bars={bars} onChange={(next) => onUpdate({ indicators: next })} />
      </div>
      <div className="chart-host">
        {ohlc && (
          <div className="ohlc-readout">
            <b>{symbol}</b>
            O {fmt(ohlc.open)} H {fmt(ohlc.high)} L {fmt(ohlc.low)} C {fmt(ohlc.close)}
          </div>
        )}
        <div ref={hostRef} className="chart-el" />
        {!info && <div className="chart-note">No coverage for {symbol}.</div>}
        {info && loading && <div className="chart-note">Loading {symbol}…</div>}
        {info && error && <div className="chart-note">Failed to load bars: {error}</div>}
        {info && !loading && !error && !bars.length && <div className="chart-note">No data for this range.</div>}
        {bars.length > 0 && (
          <button className="fit-candles-btn" title={`Fit last ${FIT_CANDLES} candles`} onClick={() => fitLastCandles(FIT_CANDLES)}>
            {FIT_CANDLES}
          </button>
        )}
      </div>
    </div>
  );
}
