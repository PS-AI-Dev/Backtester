import type { Bar } from "./types";

export interface Point {
  time: number;
  value: number;
}

export function sma(bars: Bar[], period: number): Point[] {
  const out: Point[] = [];
  let sum = 0;
  for (let i = 0; i < bars.length; i++) {
    sum += bars[i].close;
    if (i >= period) sum -= bars[i - period].close;
    if (i >= period - 1) out.push({ time: bars[i].time, value: sum / period });
  }
  return out;
}

export function ema(bars: Bar[], period: number): Point[] {
  if (bars.length < period) return [];
  const k = 2 / (period + 1);
  let prev = bars.slice(0, period).reduce((acc, b) => acc + b.close, 0) / period;
  const out: Point[] = [{ time: bars[period - 1].time, value: prev }];
  for (let i = period; i < bars.length; i++) {
    prev = bars[i].close * k + prev * (1 - k);
    out.push({ time: bars[i].time, value: prev });
  }
  return out;
}

/** Wilder's RSI. */
export function rsi(bars: Bar[], period: number): Point[] {
  if (bars.length <= period) return [];
  let gain = 0;
  let loss = 0;
  for (let i = 1; i <= period; i++) {
    const d = bars[i].close - bars[i - 1].close;
    if (d >= 0) gain += d;
    else loss -= d;
  }
  let avgGain = gain / period;
  let avgLoss = loss / period;
  const value = () => (avgLoss === 0 ? 100 : 100 - 100 / (1 + avgGain / avgLoss));
  const out: Point[] = [{ time: bars[period].time, value: value() }];
  for (let i = period + 1; i < bars.length; i++) {
    const d = bars[i].close - bars[i - 1].close;
    avgGain = (avgGain * (period - 1) + Math.max(d, 0)) / period;
    avgLoss = (avgLoss * (period - 1) + Math.max(-d, 0)) / period;
    out.push({ time: bars[i].time, value: value() });
  }
  return out;
}

export interface MacdResult {
  macd: Point[];
  signal: Point[];
  hist: Point[];
}

export function macd(bars: Bar[], fast = 12, slow = 26, signalPeriod = 9): MacdResult {
  const fastE = ema(bars, fast);
  const slowE = ema(bars, slow);
  const byTime = new Map(fastE.map((p) => [p.time, p.value]));
  const macdLine: Point[] = slowE
    .filter((p) => byTime.has(p.time))
    .map((p) => ({ time: p.time, value: byTime.get(p.time)! - p.value }));

  // EMA of the MACD line for the signal
  const signal: Point[] = [];
  if (macdLine.length >= signalPeriod) {
    const k = 2 / (signalPeriod + 1);
    let prev = macdLine.slice(0, signalPeriod).reduce((acc, p) => acc + p.value, 0) / signalPeriod;
    signal.push({ time: macdLine[signalPeriod - 1].time, value: prev });
    for (let i = signalPeriod; i < macdLine.length; i++) {
      prev = macdLine[i].value * k + prev * (1 - k);
      signal.push({ time: macdLine[i].time, value: prev });
    }
  }
  const signalByTime = new Map(signal.map((p) => [p.time, p.value]));
  const hist: Point[] = macdLine
    .filter((p) => signalByTime.has(p.time))
    .map((p) => ({ time: p.time, value: p.value - signalByTime.get(p.time)! }));
  return { macd: macdLine, signal, hist };
}

export interface BollingerResult {
  upper: Point[];
  mid: Point[];
  lower: Point[];
}

export function bollinger(bars: Bar[], period: number, mult = 2): BollingerResult {
  const upper: Point[] = [];
  const mid: Point[] = [];
  const lower: Point[] = [];
  for (let i = period - 1; i < bars.length; i++) {
    const window = bars.slice(i - period + 1, i + 1).map((b) => b.close);
    const mean = window.reduce((a, v) => a + v, 0) / period;
    const sd = Math.sqrt(window.reduce((a, v) => a + (v - mean) ** 2, 0) / period);
    const time = bars[i].time;
    mid.push({ time, value: mean });
    upper.push({ time, value: mean + mult * sd });
    lower.push({ time, value: mean - mult * sd });
  }
  return { upper, mid, lower };
}
