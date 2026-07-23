export type Tf = "1m" | "5m" | "15m" | "1h" | "1D";

export type IndicatorKind = "SMA" | "EMA" | "BB" | "RSI" | "MACD";

export interface Indicator {
  id: string;
  kind: IndicatorKind;
  period: number; // ignored by MACD (fixed 12/26/9)
}

export type DockTab = "editor" | "results";

/** One browser-window-like tab: its own chart AND its own dock (editor/results/chat) state. */
export interface ChartTabState {
  id: string;
  symbol: string;
  tf: Tf;
  indicators: Indicator[];
  dockTab: DockTab;
  selectedRunId: string | null;
  overlay: TradeOverlay | null;
  refine: RefineContext | null;
}

export interface Bar {
  time: number; // epoch seconds, server-local
  open: number;
  high: number;
  low: number;
  close: number;
}

export interface CoverageRow {
  symbol: string;
  year: number;
  month: number;
  option_days: number;
  bar_days: number;
}

/** Aggregated from coverage: what the symbol search shows. */
export interface SymbolInfo {
  symbol: string;
  firstMonth: string; // YYYY-MM
  lastMonth: string;
  months: number;
}

export interface StrategyParam {
  name: string;
  label: string;
  type: string;
  default: unknown;
}

export interface StrategyEntry {
  filename: string;
  modified: string;
  name?: string;
  description?: string;
  params?: StrategyParam[];
  valid?: boolean;
  error?: string;
  source?: string;
}

export interface GenResult {
  filename: string;
  logic: string[];
  code: string;
  valid: boolean;
  error?: string;
}

export interface RunEntry {
  id: string;
  config: Record<string, any>;
  progress: Record<string, any>;
  results: Record<string, any> | null;
}

export interface MonthlyRow {
  month: string; // YYYY-MM
  expiry: string; // YYYY-MM-DD
  trades: number;
  rejections: number;
  month_pnl: number;
  end_equity: number;
}

export interface TradeRow {
  month: string;
  legs: string;
  entry_cash_flow: number;
  exit_cash_flow: number;
  realized_pnl: number;
}

export interface RunResults {
  stats: Record<string, any> | null;
  daily: [string, number][];
  drawdown: [string, number][];
  monthly: MonthlyRow[];
  yearly: { year: string; pnl: number }[];
  trades: TradeRow[];
}

export interface TradeMarkerInfo {
  date: string; // YYYY-MM-DD (expiry / settle date)
  pnl: number;
  label: string;
}

export interface TradeOverlay {
  runId: string;
  symbol: string;
  markers: TradeMarkerInfo[];
}

/** Carried from a report's AI pointer into the editor/chat for a follow-up run. */
export interface RefineContext {
  parentRunId: string;
  strategyFile: string;
  text: string;
}
