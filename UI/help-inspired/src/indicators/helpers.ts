/** Series math shared by builtin indicator definitions and the custom-indicator sandbox.
 * All functions take/return arrays aligned 1:1 with the input bars; `null` marks the warmup
 * period before an indicator has enough history to produce a value. */

export type Series = (number | null)[];

export function sma(values: Series, length: number): Series {
  const out: Series = new Array(values.length).fill(null);
  let sum = 0;
  let count = 0;
  for (let i = 0; i < values.length; i++) {
    const v = values[i];
    sum += v ?? 0;
    count++;
    if (i >= length) {
      sum -= values[i - length] ?? 0;
      count--;
    }
    if (i >= length - 1) out[i] = sum / length;
  }
  return out;
}

export function ema(values: Series, length: number): Series {
  const out: Series = new Array(values.length).fill(null);
  const k = 2 / (length + 1);
  let prev: number | null = null;
  for (let i = 0; i < values.length; i++) {
    const v = values[i];
    if (v == null) continue;
    if (prev == null) {
      if (i < length - 1) continue;
      const window = values.slice(i - length + 1, i + 1) as number[];
      prev = window.reduce((a, x) => a + x, 0) / length;
    } else {
      prev = v * k + prev * (1 - k);
    }
    out[i] = prev;
  }
  return out;
}

/** Wilder's smoothing — used by RSI and ATR. */
export function rma(values: Series, length: number): Series {
  const out: Series = new Array(values.length).fill(null);
  let prev: number | null = null;
  for (let i = 0; i < values.length; i++) {
    const v = values[i];
    if (v == null) continue;
    if (prev == null) {
      if (i < length - 1) continue;
      const window = values.slice(i - length + 1, i + 1) as number[];
      prev = window.reduce((a, x) => a + x, 0) / length;
    } else {
      prev = (prev * (length - 1) + v) / length;
    }
    out[i] = prev;
  }
  return out;
}

export function wma(values: Series, length: number): Series {
  const out: Series = new Array(values.length).fill(null);
  const denom = (length * (length + 1)) / 2;
  for (let i = length - 1; i < values.length; i++) {
    let acc = 0;
    for (let j = 0; j < length; j++) acc += (values[i - length + 1 + j] ?? 0) * (j + 1);
    out[i] = acc / denom;
  }
  return out;
}

export function stdev(values: Series, length: number): Series {
  const out: Series = new Array(values.length).fill(null);
  for (let i = length - 1; i < values.length; i++) {
    const window = values.slice(i - length + 1, i + 1) as number[];
    const mean = window.reduce((a, v) => a + v, 0) / length;
    out[i] = Math.sqrt(window.reduce((a, v) => a + (v - mean) ** 2, 0) / length);
  }
  return out;
}

export function highest(values: Series, length: number): Series {
  const out: Series = new Array(values.length).fill(null);
  for (let i = length - 1; i < values.length; i++) {
    out[i] = Math.max(...(values.slice(i - length + 1, i + 1) as number[]));
  }
  return out;
}

export function lowest(values: Series, length: number): Series {
  const out: Series = new Array(values.length).fill(null);
  for (let i = length - 1; i < values.length; i++) {
    out[i] = Math.min(...(values.slice(i - length + 1, i + 1) as number[]));
  }
  return out;
}

/** True range series (needs the previous close, so index 0 falls back to high-low). */
export function trueRange(high: Series, low: Series, close: Series): Series {
  const out: Series = new Array(high.length).fill(null);
  for (let i = 0; i < high.length; i++) {
    const h = high[i];
    const l = low[i];
    if (h == null || l == null) continue;
    const prevClose = i > 0 ? close[i - 1] : null;
    out[i] = prevClose == null ? h - l : Math.max(h - l, Math.abs(h - prevClose), Math.abs(l - prevClose));
  }
  return out;
}

export function subtract(a: Series, b: Series): Series {
  return a.map((v, i) => (v == null || b[i] == null ? null : v - (b[i] as number)));
}

export function crossover(a: Series, b: Series): boolean[] {
  const out = new Array(a.length).fill(false);
  for (let i = 1; i < a.length; i++) {
    if (a[i - 1] == null || b[i - 1] == null || a[i] == null || b[i] == null) continue;
    out[i] = (a[i - 1] as number) <= (b[i - 1] as number) && (a[i] as number) > (b[i] as number);
  }
  return out;
}

export function crossunder(a: Series, b: Series): boolean[] {
  const out = new Array(a.length).fill(false);
  for (let i = 1; i < a.length; i++) {
    if (a[i - 1] == null || b[i - 1] == null || a[i] == null || b[i] == null) continue;
    out[i] = (a[i - 1] as number) >= (b[i - 1] as number) && (a[i] as number) < (b[i] as number);
  }
  return out;
}
