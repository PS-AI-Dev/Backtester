import { Candle } from "./api";

export type Point = { time: number; value: number };

/** Simple moving average of closes; first point at index `period - 1`. */
export function sma(candles: Candle[], period: number): Point[] {
  const out: Point[] = [];
  let sum = 0;
  for (let i = 0; i < candles.length; i++) {
    sum += candles[i].close;
    if (i >= period) sum -= candles[i - period].close;
    if (i >= period - 1) out.push({ time: candles[i].time, value: sum / period });
  }
  return out;
}

/** EMA over an array of values; null until the seed window fills. */
function emaArr(vals: number[], period: number): (number | null)[] {
  const out: (number | null)[] = new Array(vals.length).fill(null);
  if (vals.length < period) return out;
  let prev = 0;
  for (let i = 0; i < period; i++) prev += vals[i];
  prev /= period;
  out[period - 1] = prev;
  const k = 2 / (period + 1);
  for (let i = period; i < vals.length; i++) {
    prev = vals[i] * k + (prev as number) * (1 - k);
    out[i] = prev;
  }
  return out;
}

/** Exponential moving average of closes, seeded with the first window's SMA. */
export function ema(candles: Candle[], period: number): Point[] {
  const vals = emaArr(candles.map((c) => c.close), period);
  const out: Point[] = [];
  for (let i = 0; i < candles.length; i++) {
    if (vals[i] !== null) out.push({ time: candles[i].time, value: vals[i] as number });
  }
  return out;
}

/** Bollinger bands: SMA midline ± `mult` population standard deviations. */
export function bollinger(candles: Candle[], period: number, mult = 2) {
  const mid = sma(candles, period);
  const upper: Point[] = [];
  const lower: Point[] = [];
  for (let j = 0; j < mid.length; j++) {
    const end = j + period - 1;
    const mean = mid[j].value;
    let sq = 0;
    for (let w = end - period + 1; w <= end; w++) sq += (candles[w].close - mean) ** 2;
    const sd = Math.sqrt(sq / period);
    upper.push({ time: mid[j].time, value: mean + mult * sd });
    lower.push({ time: mid[j].time, value: mean - mult * sd });
  }
  return { mid, upper, lower };
}

/** Wilder's RSI (0–100). */
export function rsi(candles: Candle[], period = 14): Point[] {
  if (candles.length <= period) return [];
  let gain = 0, loss = 0;
  for (let i = 1; i <= period; i++) {
    const d = candles[i].close - candles[i - 1].close;
    if (d >= 0) gain += d; else loss -= d;
  }
  gain /= period;
  loss /= period;
  const value = () => (loss === 0 ? 100 : 100 - 100 / (1 + gain / loss));
  const out: Point[] = [{ time: candles[period].time, value: value() }];
  for (let i = period + 1; i < candles.length; i++) {
    const d = candles[i].close - candles[i - 1].close;
    gain = (gain * (period - 1) + Math.max(d, 0)) / period;
    loss = (loss * (period - 1) + Math.max(-d, 0)) / period;
    out.push({ time: candles[i].time, value: value() });
  }
  return out;
}

/** MACD line (fast EMA − slow EMA), signal EMA, and histogram. */
export function macd(candles: Candle[], fast = 12, slow = 26, signalPeriod = 9) {
  const closes = candles.map((c) => c.close);
  const f = emaArr(closes, fast);
  const s = emaArr(closes, slow);
  const line: Point[] = [];
  for (let i = 0; i < candles.length; i++) {
    if (f[i] !== null && s[i] !== null) {
      line.push({ time: candles[i].time, value: (f[i] as number) - (s[i] as number) });
    }
  }
  const sig = emaArr(line.map((p) => p.value), signalPeriod);
  const signal: Point[] = [];
  const hist: Point[] = [];
  for (let j = 0; j < line.length; j++) {
    if (sig[j] !== null) {
      signal.push({ time: line[j].time, value: sig[j] as number });
      hist.push({ time: line[j].time, value: line[j].value - (sig[j] as number) });
    }
  }
  return { line, signal, hist };
}

/** Wilder's average true range. */
export function atr(candles: Candle[], period = 14): Point[] {
  if (candles.length <= period) return [];
  const trs: number[] = [];
  for (let i = 1; i < candles.length; i++) {
    const c = candles[i], p = candles[i - 1];
    trs.push(Math.max(c.high - c.low, Math.abs(c.high - p.close), Math.abs(c.low - p.close)));
  }
  let prev = trs.slice(0, period).reduce((a, b) => a + b, 0) / period;
  const out: Point[] = [{ time: candles[period].time, value: prev }];
  for (let i = period; i < trs.length; i++) {
    prev = (prev * (period - 1) + trs[i]) / period;
    out.push({ time: candles[i + 1].time, value: prev });
  }
  return out;
}
