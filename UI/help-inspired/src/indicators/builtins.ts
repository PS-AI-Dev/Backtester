import type { Bar } from "../types";
import { ema, highest, lowest, rma, sma, stdev, subtract, trueRange, wma } from "./helpers";
import type { IndicatorDefinition } from "./types";

const closes = (bars: Bar[]) => bars.map((b) => b.close);
const highs = (bars: Bar[]) => bars.map((b) => b.high);
const lows = (bars: Bar[]) => bars.map((b) => b.low);

function maDefinition(kind: "SMA" | "EMA" | "WMA", label: string, color: string, defaultLength: number): IndicatorDefinition {
  const fn = kind === "SMA" ? sma : kind === "EMA" ? ema : wma;
  return {
    kind,
    label,
    group: "Builtin",
    pane: "overlay",
    params: [{ name: "length", label: "Length", default: defaultLength, min: 1, max: 500, step: 1 }],
    outputs: [{ name: "value", label, color, type: "line", lineWidth: 2 }],
    compute: (bars, params) => ({ value: fn(closes(bars), params.length) }),
  };
}

export const BUILTINS: IndicatorDefinition[] = [
  maDefinition("SMA", "SMA", "#3987e5", 20),
  maDefinition("EMA", "EMA", "#c98500", 21),
  maDefinition("WMA", "WMA", "#7cb342", 20),
  {
    kind: "BB",
    label: "Bollinger Bands",
    group: "Builtin",
    pane: "overlay",
    params: [
      { name: "length", label: "Length", default: 20, min: 1, max: 500, step: 1 },
      { name: "mult", label: "StdDev mult", default: 2, min: 0.5, max: 10, step: 0.5 },
    ],
    outputs: [
      { name: "upper", label: "Upper", color: "#d55181", type: "line", lineWidth: 1 },
      { name: "mid", label: "Mid", color: "#d55181", type: "line", lineWidth: 1, dashed: true },
      { name: "lower", label: "Lower", color: "#d55181", type: "line", lineWidth: 1 },
    ],
    compute: (bars, params) => {
      const c = closes(bars);
      const mid = sma(c, params.length);
      const sd = stdev(c, params.length);
      const upper = mid.map((v, i) => (v == null || sd[i] == null ? null : v + params.mult * (sd[i] as number)));
      const lower = mid.map((v, i) => (v == null || sd[i] == null ? null : v - params.mult * (sd[i] as number)));
      return { upper, mid, lower };
    },
  },
  {
    kind: "RSI",
    label: "RSI",
    group: "Builtin",
    pane: "separate",
    params: [{ name: "length", label: "Length", default: 14, min: 1, max: 200, step: 1 }],
    outputs: [{ name: "value", label: "RSI", color: "#199e70", type: "line", lineWidth: 2 }],
    referenceLines: [30, 70],
    compute: (bars, params) => {
      const c = closes(bars);
      const gains = c.map((v, i) => (i === 0 ? null : Math.max(v - c[i - 1], 0)));
      const losses = c.map((v, i) => (i === 0 ? null : Math.max(c[i - 1] - v, 0)));
      const avgGain = rma(gains, params.length);
      const avgLoss = rma(losses, params.length);
      const value = avgGain.map((g, i) => {
        const l = avgLoss[i];
        if (g == null || l == null) return null;
        if (l === 0) return 100;
        return 100 - 100 / (1 + g / l);
      });
      return { value };
    },
  },
  {
    kind: "MACD",
    label: "MACD",
    group: "Builtin",
    pane: "separate",
    params: [
      { name: "fast", label: "Fast", default: 12, min: 1, max: 100, step: 1 },
      { name: "slow", label: "Slow", default: 26, min: 1, max: 200, step: 1 },
      { name: "signal", label: "Signal", default: 9, min: 1, max: 100, step: 1 },
    ],
    outputs: [
      { name: "macd", label: "MACD", color: "#9085e9", type: "line", lineWidth: 2 },
      { name: "signal", label: "Signal", color: "#c98500", type: "line", lineWidth: 1 },
      { name: "hist", label: "Histogram", color: "#0ca30c", type: "histogram" },
    ],
    compute: (bars, params) => {
      const c = closes(bars);
      const macdLine = subtract(ema(c, params.fast), ema(c, params.slow));
      const signal = ema(macdLine, params.signal);
      const hist = subtract(macdLine, signal);
      return { macd: macdLine, signal, hist };
    },
  },
  {
    kind: "ATR",
    label: "ATR",
    group: "Builtin",
    pane: "separate",
    params: [{ name: "length", label: "Length", default: 14, min: 1, max: 200, step: 1 }],
    outputs: [{ name: "value", label: "ATR", color: "#e57373", type: "line", lineWidth: 2 }],
    compute: (bars, params) => ({ value: rma(trueRange(highs(bars), lows(bars), closes(bars)), params.length) }),
  },
  {
    kind: "STOCH",
    label: "Stochastic",
    group: "Builtin",
    pane: "separate",
    params: [
      { name: "kLength", label: "%K Length", default: 14, min: 1, max: 200, step: 1 },
      { name: "kSmooth", label: "%K Smoothing", default: 3, min: 1, max: 50, step: 1 },
      { name: "dLength", label: "%D Length", default: 3, min: 1, max: 50, step: 1 },
    ],
    outputs: [
      { name: "k", label: "%K", color: "#3987e5", type: "line", lineWidth: 2 },
      { name: "d", label: "%D", color: "#c98500", type: "line", lineWidth: 1 },
    ],
    referenceLines: [20, 80],
    compute: (bars, params) => {
      const c = closes(bars);
      const hh = highest(highs(bars), params.kLength);
      const ll = lowest(lows(bars), params.kLength);
      const rawK = c.map((v, i) => {
        const h = hh[i];
        const l = ll[i];
        if (h == null || l == null) return null;
        return h === l ? 100 : ((v - l) / (h - l)) * 100;
      });
      const k = sma(rawK, params.kSmooth);
      const d = sma(k, params.dLength);
      return { k, d };
    },
  },
  {
    kind: "DONCHIAN",
    label: "Donchian Channel",
    group: "Builtin",
    pane: "overlay",
    params: [{ name: "length", label: "Length", default: 20, min: 1, max: 500, step: 1 }],
    outputs: [
      { name: "upper", label: "Upper", color: "#7986cb", type: "line", lineWidth: 1 },
      { name: "basis", label: "Basis", color: "#7986cb", type: "line", lineWidth: 1, dashed: true },
      { name: "lower", label: "Lower", color: "#7986cb", type: "line", lineWidth: 1 },
    ],
    compute: (bars, params) => {
      const upper = highest(highs(bars), params.length);
      const lower = lowest(lows(bars), params.length);
      const basis = upper.map((v, i) => (v == null || lower[i] == null ? null : (v + (lower[i] as number)) / 2));
      return { upper, basis, lower };
    },
  },
];
