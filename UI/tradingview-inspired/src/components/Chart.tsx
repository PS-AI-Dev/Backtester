import {
  ColorType,
  IChartApi,
  LineWidth,
  PriceScaleMode,
  Time,
  createChart,
} from "lightweight-charts";
import { useEffect, useRef } from "react";

import { useTheme } from "../App";

export type ChartSeries =
  | { kind: "candles"; data: { time: number; open: number; high: number; low: number; close: number }[]; up?: string; down?: string }
  | { kind: "bars"; data: { time: number; open: number; high: number; low: number; close: number }[]; up?: string; down?: string }
  | { kind: "line"; data: { time: number; value: number }[]; color?: string; lineWidth?: number; priceScaleId?: string }
  | { kind: "area"; data: { time: number; value: number }[]; color?: string }
  | { kind: "hist"; data: { time: number; value: number }[] };

function tokens() {
  const css = getComputedStyle(document.documentElement);
  const v = (name: string) => css.getPropertyValue(name).trim();
  return {
    ink3: v("--ink-3"), line: v("--line"), lineStrong: v("--line-strong"),
    accent: v("--accent"), gain: v("--gain"), loss: v("--loss"),
    // colors may be passed as a CSS var name ("--series-1") so they re-theme
    resolve: (c: string) => (c.startsWith("--") ? v(c) : c),
  };
}

const SCALE_MODES = {
  normal: PriceScaleMode.Normal,
  log: PriceScaleMode.Logarithmic,
  percent: PriceScaleMode.Percentage,
};

/** One lightweight-charts instance; recreated when data or theme changes. */
export default function Chart({
  series,
  height,
  fill = false,
  timeVisible = true,
  timeAxis = true,
  grid = true,
  scaleMode = "normal",
  priceFormatter,
  onReady,
}: {
  series: ChartSeries[];
  height?: number;
  fill?: boolean;
  timeVisible?: boolean;
  timeAxis?: boolean;
  grid?: boolean;
  scaleMode?: keyof typeof SCALE_MODES;
  priceFormatter?: (v: number) => string;
  onReady?: (chart: IChartApi | null) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const theme = useTheme();

  useEffect(() => {
    if (!box.current) return;
    const el = box.current;
    const t = tokens();
    const hasLeftScale = series.some((s) => s.kind === "line" && s.priceScaleId === "left");
    const chart: IChartApi = createChart(el, {
      height: fill ? el.clientHeight : height ?? 320,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: t.ink3,
        fontFamily: "Cascadia Mono, Consolas, ui-monospace, monospace",
        fontSize: 11,
      },
      grid: {
        vertLines: { visible: false },
        horzLines: { visible: grid, color: t.line, style: 0 },
      },
      timeScale: { visible: timeAxis, timeVisible, secondsVisible: false, borderColor: t.lineStrong },
      rightPriceScale: { borderColor: t.lineStrong, mode: SCALE_MODES[scaleMode] },
      leftPriceScale: { visible: hasLeftScale, borderColor: t.lineStrong },
      localization: priceFormatter ? { priceFormatter } : undefined,
      crosshair: { horzLine: { labelBackgroundColor: t.accent }, vertLine: { labelBackgroundColor: t.accent } },
    });
    for (const s of series) {
      if (s.kind === "candles") {
        const up = t.resolve(s.up ?? t.gain), down = t.resolve(s.down ?? t.loss);
        chart
          .addCandlestickSeries({
            upColor: up, downColor: down, borderVisible: false,
            wickUpColor: up, wickDownColor: down,
          })
          .setData(s.data.map((d) => ({ ...d, time: d.time as Time })));
      } else if (s.kind === "bars") {
        chart
          .addBarSeries({ upColor: t.resolve(s.up ?? t.gain), downColor: t.resolve(s.down ?? t.loss), thinBars: false })
          .setData(s.data.map((d) => ({ ...d, time: d.time as Time })));
      } else if (s.kind === "line") {
        chart
          .addLineSeries({
            color: t.resolve(s.color ?? t.accent),
            lineWidth: (s.lineWidth ?? 2) as LineWidth,
            priceScaleId: s.priceScaleId,
            priceLineVisible: false,
            lastValueVisible: s.priceScaleId === "left",
          })
          .setData(s.data.map((d) => ({ ...d, time: d.time as Time })));
      } else if (s.kind === "area") {
        const color = t.resolve(s.color ?? t.accent);
        chart
          .addAreaSeries({
            lineColor: color,
            topColor: color + "22", // ~13% wash
            bottomColor: "transparent",
            lineWidth: 2,
          })
          .setData(s.data.map((d) => ({ ...d, time: d.time as Time })));
      } else {
        chart
          .addHistogramSeries({ priceLineVisible: false, lastValueVisible: false })
          .setData(s.data.map((d) => ({
            time: d.time as Time, value: d.value,
            color: (d.value >= 0 ? t.resolve(t.gain) : t.resolve(t.loss)) + "99",
          })));
      }
    }
    chart.timeScale().fitContent();
    const resize = () =>
      chart.applyOptions(fill
        ? { width: el.clientWidth, height: el.clientHeight }
        : { width: el.clientWidth });
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(el);
    onReady?.(chart);
    return () => {
      onReady?.(null);
      ro.disconnect();
      chart.remove();
    };
  }, [series, height, fill, theme, timeVisible, timeAxis, grid, scaleMode, priceFormatter, onReady]);

  return <div className="chartbox" ref={box} />;
}

export const dateToTime = (iso: string): number =>
  Math.floor(new Date(iso + "T00:00:00Z").getTime() / 1000);
