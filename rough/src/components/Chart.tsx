import {
  ColorType,
  IChartApi,
  LineWidth,
  Time,
  createChart,
} from "lightweight-charts";
import { useEffect, useRef } from "react";

import { useTheme } from "../App";

type Series =
  | { kind: "candles"; data: { time: number; open: number; high: number; low: number; close: number }[] }
  | { kind: "line"; data: { time: number; value: number }[]; color?: string; lineWidth?: number }
  | { kind: "area"; data: { time: number; value: number }[]; color?: string };

function tokens() {
  const css = getComputedStyle(document.documentElement);
  const v = (name: string) => css.getPropertyValue(name).trim();
  return {
    ink3: v("--ink-3"), line: v("--line"), lineStrong: v("--line-strong"),
    accent: v("--accent"), gain: v("--gain-mark"), loss: v("--loss-mark"),
    // colors may be passed as a CSS var name ("--series-1") so they re-theme
    resolve: (c: string) => (c.startsWith("--") ? v(c) : c),
  };
}

/** One lightweight-charts instance; recreated when data or theme changes. */
export default function Chart({
  series,
  height = 320,
  timeVisible = true,
  priceFormatter,
}: {
  series: Series[];
  height?: number;
  timeVisible?: boolean;
  priceFormatter?: (v: number) => string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const theme = useTheme();

  useEffect(() => {
    if (!box.current) return;
    const t = tokens();
    const chart: IChartApi = createChart(box.current, {
      height,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: t.ink3,
        fontFamily: "Cascadia Mono, Consolas, ui-monospace, monospace",
        fontSize: 11,
      },
      grid: {
        vertLines: { visible: false },
        horzLines: { color: t.line, style: 0 },
      },
      timeScale: { timeVisible, secondsVisible: false, borderColor: t.lineStrong },
      rightPriceScale: { borderColor: t.lineStrong },
      localization: priceFormatter ? { priceFormatter } : undefined,
      crosshair: { horzLine: { labelBackgroundColor: t.accent }, vertLine: { labelBackgroundColor: t.accent } },
    });
    for (const s of series) {
      if (s.kind === "candles") {
        chart
          .addCandlestickSeries({
            upColor: t.gain, downColor: t.loss, borderVisible: false,
            wickUpColor: t.gain, wickDownColor: t.loss,
          })
          .setData(s.data.map((d) => ({ ...d, time: d.time as Time })));
      } else if (s.kind === "line") {
        chart
          .addLineSeries({
            color: t.resolve(s.color ?? t.accent),
            lineWidth: (s.lineWidth ?? 2) as LineWidth,
            priceLineVisible: false,
            lastValueVisible: false,
          })
          .setData(s.data.map((d) => ({ ...d, time: d.time as Time })));
      } else {
        const color = t.resolve(s.color ?? t.accent);
        chart
          .addAreaSeries({
            lineColor: color,
            topColor: color + "22", // ~13% wash
            bottomColor: "transparent",
            lineWidth: 2,
          })
          .setData(s.data.map((d) => ({ ...d, time: d.time as Time })));
      }
    }
    chart.timeScale().fitContent();
    const resize = () => box.current && chart.applyOptions({ width: box.current.clientWidth });
    resize();
    window.addEventListener("resize", resize);
    return () => {
      window.removeEventListener("resize", resize);
      chart.remove();
    };
  }, [series, height, theme, timeVisible, priceFormatter]);

  return <div className="chartbox" ref={box} />;
}

export const dateToTime = (iso: string): number =>
  Math.floor(new Date(iso + "T00:00:00Z").getTime() / 1000);
