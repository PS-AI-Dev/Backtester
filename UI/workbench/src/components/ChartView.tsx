import {
  CandlestickSeries,
  createChart,
  createSeriesMarkers,
  HistogramSeries,
  LineSeries,
  LineStyle,
  type CandlestickData,
  type ISeriesApi,
  type SeriesMarker,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useRef, useState } from "react";

import { api } from "../api";
import { bollinger, ema, macd, rsi, sma, type Point } from "../indicators";
import type { Bar, ChartTabState, Indicator, IndicatorKind, SymbolInfo, Tf, TradeOverlay } from "../types";

const UP = "#0ca30c";
const DOWN = "#d03b3b";
const COLORS: Record<IndicatorKind, string> = {
  SMA: "#3987e5",
  EMA: "#c98500",
  BB: "#d55181",
  RSI: "#199e70",
  MACD: "#9085e9",
};
const DEFAULT_PERIOD: Record<IndicatorKind, number> = { SMA: 20, EMA: 21, BB: 20, RSI: 14, MACD: 12 };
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
  tab: ChartTabState;
  info: SymbolInfo | undefined;
  overlay: TradeOverlay | null;
  onUpdate: (patch: Partial<ChartTabState>) => void;
}

export default function ChartView({ tab, info, overlay, onUpdate }: Props) {
  const hostRef = useRef<HTMLDivElement>(null);
  const [bars, setBars] = useState<Bar[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ohlc, setOhlc] = useState<CandlestickData<Time> | null>(null);
  const [hline, setHline] = useState(false);
  const hlineRef = useRef(false);
  hlineRef.current = hline;
  const [nonce, setNonce] = useState(0); // bump to force a chart rebuild (clear lines)

  useEffect(() => {
    if (!info) return;
    const { start, end } = rangeFor(tab.tf, info);
    let stale = false;
    setLoading(true);
    setError(null);
    api
      .bars(tab.symbol, start, end, tab.tf)
      .then((rows) => !stale && setBars(rows))
      .catch((e) => !stale && setError(String(e.message ?? e)))
      .finally(() => !stale && setLoading(false));
    return () => {
      stale = true;
    };
  }, [tab.symbol, tab.tf, info]);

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
      timeScale: { timeVisible: tab.tf !== "1D", secondsVisible: false, borderColor: "#383835" },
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

    const toLine = (pts: Point[]) => pts.map((p) => ({ time: shift(p.time), value: p.value }));
    let nextPane = 1;
    for (const ind of tab.indicators) {
      const color = COLORS[ind.kind];
      if (ind.kind === "SMA" || ind.kind === "EMA") {
        const series = chart.addSeries(LineSeries, {
          color,
          lineWidth: 2,
          priceLineVisible: false,
          lastValueVisible: false,
        });
        series.setData(toLine(ind.kind === "SMA" ? sma(bars, ind.period) : ema(bars, ind.period)));
      } else if (ind.kind === "BB") {
        const bands = bollinger(bars, ind.period);
        for (const [pts, style] of [
          [bands.upper, LineStyle.Solid],
          [bands.mid, LineStyle.Dashed],
          [bands.lower, LineStyle.Solid],
        ] as const) {
          const series = chart.addSeries(LineSeries, {
            color,
            lineWidth: 1,
            lineStyle: style,
            priceLineVisible: false,
            lastValueVisible: false,
          });
          series.setData(toLine(pts));
        }
      } else if (ind.kind === "RSI") {
        const pane = nextPane++;
        const series = chart.addSeries(LineSeries, { color, lineWidth: 2, priceLineVisible: false }, pane);
        series.setData(toLine(rsi(bars, ind.period)));
        for (const level of [30, 70]) {
          series.createPriceLine({
            price: level,
            color: "#383835",
            lineWidth: 1,
            lineStyle: LineStyle.Dashed,
            axisLabelVisible: false,
            title: "",
          });
        }
      } else if (ind.kind === "MACD") {
        const pane = nextPane++;
        const result = macd(bars);
        const hist = chart.addSeries(HistogramSeries, { priceLineVisible: false, lastValueVisible: false }, pane);
        hist.setData(
          result.hist.map((p) => ({
            time: shift(p.time),
            value: p.value,
            color: p.value >= 0 ? "rgba(12,163,12,0.6)" : "rgba(208,59,59,0.6)",
          })),
        );
        const line = chart.addSeries(LineSeries, { color, lineWidth: 2, priceLineVisible: false }, pane);
        line.setData(toLine(result.macd));
        const signal = chart.addSeries(LineSeries, { color: "#c98500", lineWidth: 1, priceLineVisible: false }, pane);
        signal.setData(toLine(result.signal));
      }
    }
    chart.panes().forEach((pane, i) => {
      if (i > 0) pane.setHeight(110);
    });

    // Saved horizontal lines for this symbol.
    const linesKey = `wb:lines:${tab.symbol}`;
    const savedLines: number[] = JSON.parse(localStorage.getItem(linesKey) ?? "[]");
    const drawLine = (price: number) =>
      candles.createPriceLine({
        price,
        color: "#898781",
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: "",
      });
    savedLines.forEach(drawLine);

    chart.subscribeClick((param) => {
      if (!hlineRef.current || !param.point) return;
      const price = candles.coordinateToPrice(param.point.y);
      if (price === null) return;
      const rounded = Math.round(price * 100) / 100;
      const lines: number[] = JSON.parse(localStorage.getItem(linesKey) ?? "[]");
      lines.push(rounded);
      localStorage.setItem(linesKey, JSON.stringify(lines));
      drawLine(rounded);
      setHline(false);
    });

    chart.subscribeCrosshairMove((param) => {
      const point = param.seriesData.get(candles as ISeriesApi<"Candlestick">) as
        | CandlestickData<Time>
        | undefined;
      setOhlc(point ?? data[data.length - 1] ?? null);
    });

    // Trade markers from a backtest report (daily view only — markers sit on expiry days).
    if (overlay && overlay.symbol === tab.symbol && tab.tf === "1D") {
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
    return () => chart.remove();
  }, [bars, tab.indicators, tab.symbol, tab.tf, overlay, nonce]);

  const addIndicator = (kind: IndicatorKind) => {
    const ind: Indicator = { id: `${kind}-${Date.now()}`, kind, period: DEFAULT_PERIOD[kind] };
    onUpdate({ indicators: [...tab.indicators, ind] });
  };
  const removeIndicator = (id: string) =>
    onUpdate({ indicators: tab.indicators.filter((i) => i.id !== id) });
  const clearLines = () => {
    localStorage.removeItem(`wb:lines:${tab.symbol}`);
    setNonce((n) => n + 1);
  };

  const fmt = (v: number) => v.toFixed(2);
  return (
    <div className="chart-area">
      <div className="chart-toolbar">
        <span className="sym">{tab.symbol}</span>
        {TFS.map((tf) => (
          <button key={tf} className={tf === tab.tf ? "active" : ""} onClick={() => onUpdate({ tf })}>
            {tf}
          </button>
        ))}
        <span className="sep" />
        <select
          value=""
          onChange={(e) => e.target.value && addIndicator(e.target.value as IndicatorKind)}
        >
          <option value="">+ Indicator</option>
          <option value="SMA">SMA</option>
          <option value="EMA">EMA</option>
          <option value="BB">Bollinger Bands</option>
          <option value="RSI">RSI</option>
          <option value="MACD">MACD</option>
        </select>
        {tab.indicators.map((ind) => (
          <span key={ind.id} className="chip">
            <span className="dot" style={{ background: COLORS[ind.kind] }} />
            {ind.kind === "MACD" ? "MACD 12/26/9" : `${ind.kind} ${ind.period}`}
            <button onClick={() => removeIndicator(ind.id)}>×</button>
          </span>
        ))}
        <span className="sep" />
        <button className={hline ? "active" : ""} onClick={() => setHline(!hline)} title="Click the chart to place a horizontal line">
          ― H-Line
        </button>
        <button onClick={clearLines}>Clear lines</button>
      </div>
      <div className="chart-host">
        {ohlc && (
          <div className="ohlc-readout">
            <b>{tab.symbol}</b>
            O {fmt(ohlc.open)} H {fmt(ohlc.high)} L {fmt(ohlc.low)} C {fmt(ohlc.close)}
          </div>
        )}
        <div ref={hostRef} className="chart-el" />
        {loading && <div className="chart-note">Loading {tab.symbol}…</div>}
        {error && <div className="chart-note">Failed to load bars: {error}</div>}
        {!loading && !error && !bars.length && <div className="chart-note">No data for this range.</div>}
      </div>
    </div>
  );
}
