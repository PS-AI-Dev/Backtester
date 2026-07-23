// Client-side persistence: admin-managed defaults and saved chart layouts.
// Lives in localStorage until a real user/settings backend exists.

export type AppSettings = {
  theme: "dark" | "light";
  defaultSymbol: string;
  initialCash: string;
  costRate: string;
  marginRate: string;
};

export const DEFAULT_SETTINGS: AppSettings = {
  theme: "dark",
  defaultSymbol: "NIFTY",
  initialCash: "500000",
  costRate: "0.001",
  marginRate: "0.12",
};

const SETTINGS_KEY = "tv-app-settings";
const PRESETS_KEY = "tv-chart-presets";

export function loadSettings(): AppSettings {
  try {
    return { ...DEFAULT_SETTINGS, ...JSON.parse(localStorage.getItem(SETTINGS_KEY) ?? "{}") };
  } catch {
    return { ...DEFAULT_SETTINGS };
  }
}

export function saveSettings(s: AppSettings): void {
  localStorage.setItem(SETTINGS_KEY, JSON.stringify(s));
}

// ---- chart layout presets -------------------------------------------------

export type OverlayDef = { id: number; type: "SMA" | "EMA" | "BB"; period: number; slot: number };
export type PaneDef = { type: "RSI" | "MACD" | "ATR"; period: number };
export type CompareDef = { expiry: string; type: string; strike: number; slot: number };

export type Appearance = {
  style: "candles" | "bars" | "line" | "area";
  palette: "classic" | "ocean" | "violet";
  grid: boolean;
  scale: "normal" | "log" | "percent";
};

export const DEFAULT_APPEARANCE: Appearance = {
  style: "candles", palette: "classic", grid: true, scale: "normal",
};

export type ChartPreset = {
  overlays: OverlayDef[];
  panes: PaneDef[];
  compare: CompareDef | null;
  appearance: Appearance;
};

export function loadPresets(): Record<string, ChartPreset> {
  try {
    return JSON.parse(localStorage.getItem(PRESETS_KEY) ?? "{}");
  } catch {
    return {};
  }
}

export function savePresets(presets: Record<string, ChartPreset>): void {
  localStorage.setItem(PRESETS_KEY, JSON.stringify(presets));
}
