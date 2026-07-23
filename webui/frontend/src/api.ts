export type Coverage = {
  symbol: string;
  year: number;
  month: number;
  option_days: number;
  bar_days: number;
};

export type DayInfo = { date: string; has_options: boolean };

export type Candle = { time: number; open: number; high: number; low: number; close: number };

export type Contract = { expiry: string; strike: number; type: string; ticks: number };

export type StrategyMeta = {
  filename: string;
  modified: string;
  name?: string;
  description?: string;
  params?: { name: string; label: string; type: string; default: unknown }[];
  error?: string;
  source?: string;
};

export type RunEntry = {
  id: string;
  config: {
    strategy_file: string;
    strategy_params: Record<string, unknown>;
    symbol: string;
    start_month: string;
    end_month: string;
    initial_cash: number;
    created?: string;
  };
  progress: {
    status: string;
    months_total?: number;
    months_done?: number;
    month?: string;
    equity?: number;
    error?: string;
  };
  results: Record<string, number | string> | null;
};

export type RunResults = {
  stats: Record<string, number | string> | null;
  daily: [string, number][];
  drawdown: [string, number][];
  monthly: {
    month: string; expiry: string; trades: number; rejections: number;
    month_pnl: number; end_equity: number;
  }[];
  yearly: { year: string; pnl: number }[];
  trades: {
    month: string; legs: string; entry_cash_flow: number;
    exit_cash_flow: number; realized_pnl: number;
  }[];
};

export type AIStrategy = {
  filename: string;
  logic: string[];
  code: string;
  valid: boolean;
  error?: string;
};

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch { /* non-JSON error body */ }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  get: <T>(url: string) => request<T>(url),
  post: <T>(url: string, body?: unknown) =>
    request<T>(url, {
      method: "POST",
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }),
  put: <T>(url: string, body: unknown) =>
    request<T>(url, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  del: <T>(url: string) => request<T>(url, { method: "DELETE" }),
  upload: <T>(url: string, files: File[]) => {
    const form = new FormData();
    for (const file of files) form.append("files", file);
    return request<T>(url, { method: "POST", body: form });
  },
};

export const fmtINR = (v: number) =>
  v.toLocaleString("en-IN", { maximumFractionDigits: 0 });
export const fmtSign = (v: number) => (v >= 0 ? "+" : "−") + fmtINR(Math.abs(v));
