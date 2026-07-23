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

/** Exponential moving average, seeded with the SMA of the first window. */
export function ema(candles: Candle[], period: number): Point[] {
  if (candles.length < period) return [];
  const k = 2 / (period + 1);
  let prev = candles.slice(0, period).reduce((a, c) => a + c.close, 0) / period;
  const out: Point[] = [{ time: candles[period - 1].time, value: prev }];
  for (let i = period; i < candles.length; i++) {
    prev = candles[i].close * k + prev * (1 - k);
    out.push({ time: candles[i].time, value: prev });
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
