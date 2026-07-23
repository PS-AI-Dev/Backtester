import type { Tab, TabSnapshot } from "./types";

const STORAGE_KEY = "hi.tabs.v1";
const DEFAULT_SYMBOL = "NIFTY";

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
    indicators: s.indicators ?? [],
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
