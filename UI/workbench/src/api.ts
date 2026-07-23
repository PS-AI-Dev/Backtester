import type { Bar, CoverageRow, GenResult, RunEntry, RunResults, StrategyEntry, Tf } from "./types";

async function j<T>(promise: Promise<Response>): Promise<T> {
  const resp = await promise;
  if (!resp.ok) {
    let message = `HTTP ${resp.status}`;
    try {
      const body = await resp.json();
      message = typeof body.detail === "string" ? body.detail : JSON.stringify(body);
    } catch {
      /* keep the status message */
    }
    throw new Error(message);
  }
  return resp.json();
}

const post = (url: string, body?: unknown): Promise<Response> =>
  fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });

export interface LaunchRequest {
  strategy_file: string;
  strategy_params: Record<string, unknown>;
  symbol: string;
  start_month: string;
  end_month: string;
  initial_cash: number;
  parent_run_id?: string | null;
}

export const api = {
  coverage: () => j<CoverageRow[]>(fetch("/api/data/coverage")),
  bars: (symbol: string, start: string, end: string, tf: Tf) =>
    j<Bar[]>(fetch(`/api/data/bars?symbol=${encodeURIComponent(symbol)}&start=${start}&end=${end}&tf=${tf}`)),

  strategies: () => j<StrategyEntry[]>(fetch("/api/strategies")),
  strategy: (filename: string) => j<StrategyEntry>(fetch(`/api/strategies/${encodeURIComponent(filename)}`)),
  saveStrategy: (filename: string, source: string) =>
    j<StrategyEntry>(
      fetch(`/api/strategies/${encodeURIComponent(filename)}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source }),
      }),
    ),

  generate: (description: string) => j<GenResult>(post("/api/ai/strategies/generate", { description })),

  runs: () => j<RunEntry[]>(fetch("/api/runs")),
  run: (id: string) => j<RunEntry>(fetch(`/api/runs/${id}`)),
  launchRun: (body: LaunchRequest) => j<{ id: string }>(post("/api/runs", body)),
  cancelRun: (id: string) => j<Record<string, string>>(post(`/api/runs/${id}/cancel`)),
  results: (id: string) => j<RunResults>(fetch(`/api/runs/${id}/results`)),
  analysis: (id: string) => j<{ markdown: string }>(fetch(`/api/runs/${id}/analysis`)),
  createAnalysis: (id: string) => j<{ markdown: string }>(post(`/api/runs/${id}/analysis`)),
};
