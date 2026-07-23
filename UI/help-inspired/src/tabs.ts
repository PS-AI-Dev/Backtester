import type { Indicator, Tab, TabSnapshot } from "./types";

const STORAGE_KEY = "hi.tabs.v1";
const DEFAULT_SYMBOL = "NIFTY";

/** Pre-params-schema indicators were persisted as `{kind, period}`. Normalize those
 * into the current `{kind, params}` shape so old localStorage sessions still load. */
function migrateIndicator(raw: Indicator | (Omit<Indicator, "params"> & { period?: number })): Indicator {
  if ("params" in raw && raw.params) return raw as Indicator;
  const period = (raw as { period?: number }).period ?? 20;
  const params: Record<string, number> =
    raw.kind === "MACD" ? { fast: 12, slow: 26, signal: 9 } : raw.kind === "BB" ? { length: period, mult: 2 } : { length: period };
  return { id: raw.id, kind: raw.kind, params };
}

export function newTab(symbol: string = DEFAULT_SYMBOL): Tab {
  return {
    id: crypto.randomUUID(),
    symbol,
    tf: "1D",
    indicators: [],
    mode: "editor",
    filename: null,
    source: "",
    dirty: false,
    meta: null,
    editorStatus: null,
    logic: [],
    selectedRunId: null,
    overlay: null,
    refine: null,
  };
}

/** Reconstructs a tab from a persisted snapshot. Transient fields (chat history,
 * unsaved source, run results) start empty — the caller re-fetches what it can. */
function tabFromSnapshot(s: TabSnapshot): Tab {
  return {
    id: s.id,
    symbol: s.symbol,
    tf: s.tf,
    indicators: (s.indicators ?? []).map(migrateIndicator),
    mode: s.mode ?? "editor",
    filename: s.filename ?? null,
    source: "",
    dirty: false,
    meta: null,
    editorStatus: null,
    logic: [],
    selectedRunId: s.selectedRunId ?? null,
    overlay: null,
    refine: null,
  };
}

export function loadPersistedTabs(): { tabs: Tab[]; activeId: string } | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { tabs: TabSnapshot[]; activeId: string };
    if (!Array.isArray(parsed.tabs) || !parsed.tabs.length) return null;
    const tabs = parsed.tabs.map(tabFromSnapshot);
    const activeId = tabs.some((t) => t.id === parsed.activeId) ? parsed.activeId : tabs[0].id;
    return { tabs, activeId };
  } catch {
    return null;
  }
}

export function savePersistedTabs(tabs: Tab[], activeId: string): void {
  const snapshot: TabSnapshot[] = tabs.map((t) => ({
    id: t.id,
    symbol: t.symbol,
    tf: t.tf,
    indicators: t.indicators,
    mode: t.mode,
    filename: t.filename,
    selectedRunId: t.selectedRunId,
  }));
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ tabs: snapshot, activeId }));
  } catch {
    /* storage full/unavailable — session just won't restore */
  }
}
