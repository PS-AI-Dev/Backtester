import {
  ColorType,
  IChartApi,
  Time,
  createChart,
} from "lightweight-charts";
import { useEffect, useRef } from "react";

import { useTheme } from "../App";

type Series =
  | { kind: "candles"; data: { time: number; open: number; high: number; low: number; close: number }[] }
  | { kind: "line"; data: { time: number; value: number }[]; color?: string }
  | { kind: "area"; data: { time: number; value: number }[]; color?: string };

function tokens() {
  const css = getComputedStyle(document.documentElement);
  const v = (name: string) => css.getPropertyValue(name).trim();
  return {
    surface: v("--surface"), ink: v("--ink"), ink3: v("--ink-3"), rule: v("--rule"),
    accent: v("--accent"), gain: v("--gain"), loss: v("--loss"),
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
        fontFamily: "Consolas, ui-monospace, monospace",
      },
      grid: {
        vertLines: { color: t.rule, style: 1 },
        horzLines: { color: t.rule, style: 1 },
      },
      timeScale: { timeVisible, secondsVisible: false, borderColor: t.rule },
      rightPriceScale: { borderColor: t.rule },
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
          .addLineSeries({ color: s.color ?? t.accent, lineWidth: 2 })
          .setData(s.data.map((d) => ({ ...d, time: d.time as Time })));
      } else {
        chart
          .addAreaSeries({
            lineColor: s.color ?? t.accent,
            topColor: "transparent",
            bottomColor: (s.color ?? t.accent) + "26",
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
