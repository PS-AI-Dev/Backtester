import { AreaSeries, createChart } from "lightweight-charts";
import { useEffect, useRef } from "react";

/** Equity curve with the library's built-in crosshair + axis tooltips. */
export default function EquityChart({ daily }: { daily: [string, number][] }) {
  const hostRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = hostRef.current;
    if (!el || !daily.length) return;
    const chart = createChart(el, {
      autoSize: true,
      layout: { background: { color: "#1a1a19" }, textColor: "#898781" },
      grid: { vertLines: { visible: false }, horzLines: { color: "#2c2c2a" } },
      timeScale: { borderColor: "#383835" },
      rightPriceScale: { borderColor: "#383835" },
    });
    const series = chart.addSeries(AreaSeries, {
      lineColor: "#3987e5",
      lineWidth: 2,
      topColor: "rgba(57,135,229,0.25)",
      bottomColor: "rgba(57,135,229,0.0)",
      priceLineVisible: false,
    });
    series.setData(daily.map(([date, value]) => ({ time: date, value })));
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [daily]);

  return <div ref={hostRef} className="equity-host" style={{ height: 150 }} />;
}
