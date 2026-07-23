import { api } from "../api";
import type { RefineContext, StrategyEntry, SymbolInfo, Tab } from "../types";
import BacktestView from "./BacktestView";
import ChartPanel from "./ChartPanel";
import ChatPanel from "./ChatPanel";
import EditorView from "./EditorView";

const NEW_FILE_TEMPLATE = `"""New strategy — describe it to the AI assistant on the right,
or write it by hand against the backtester strategy contract."""
`;

interface Props {
  tab: Tab;
  onChange: (patch: Partial<Tab>) => void;
  symbols: SymbolInfo[];
  files: StrategyEntry[];
  onFilesChange: () => void;
  topHeight: number;
  leftWidth: number;
  onDrag: (which: "h" | "v") => void;
}

/** One window's worth of chart + editor/backtester + chat, driven entirely by its `tab`
 * state. Layout (pane sizes) is shared chrome, passed in rather than owned here. */
export default function Workspace({
  tab,
  onChange,
  symbols,
  files,
  onFilesChange,
  topHeight,
  leftWidth,
  onDrag,
}: Props) {
  const info = symbols.find((s) => s.symbol === tab.symbol);

  // ---- strategy file actions ----
  const openFile = async (name: string) => {
    try {
      const entry = await api.strategy(name);
      onChange({
        filename: name,
        source: entry.source ?? "",
        meta: entry,
        dirty: false,
        editorStatus: null,
        logic: [], // logic is AI-derived; a plain open has none
      });
    } catch (e: any) {
      onChange({ editorStatus: `Open failed: ${e.message ?? e}` });
    }
  };

  const newFile = () => {
    const name = window.prompt("New strategy filename (snake_case.py):", "my_strategy.py");
    if (!name) return;
    onChange({
      filename: name,
      source: NEW_FILE_TEMPLATE,
      meta: null,
      dirty: true,
      editorStatus: null,
      logic: [],
    });
  };

  const saveFile = async () => {
    if (!tab.filename) return;
    try {
      const entry = await api.saveStrategy(tab.filename, tab.source);
      onChange({ meta: entry, dirty: false, editorStatus: null });
      onFilesChange();
    } catch (e: any) {
      onChange({ editorStatus: `Save failed: ${e.message ?? e}` });
    }
  };

  const openGenerated = (name: string, code: string) => {
    onChange({ filename: name, source: code, meta: null, dirty: true, mode: "editor" });
  };

  // ---- run / refine wiring ----
  const onRunLaunched = (id: string) => {
    onChange({ selectedRunId: id, mode: "backtester", refine: tab.refine ? null : tab.refine });
  };

  const startRefine = (ctx: RefineContext) => {
    onChange({ refine: ctx });
    if (ctx.strategyFile && ctx.strategyFile !== tab.filename) void openFile(ctx.strategyFile);
  };

  return (
    <>
      <div className="pane-top" style={{ height: topHeight }}>
        <ChartPanel
          symbol={tab.symbol}
          tf={tab.tf}
          indicators={tab.indicators}
          info={info}
          symbols={symbols}
          overlay={tab.overlay}
          onUpdate={(patch) => onChange(patch)}
        />
      </div>

      <div className="divider-h" onMouseDown={() => onDrag("h")} />

      <div className="pane-bottom">
        <div className="pane-left" style={{ width: leftWidth }}>
          <div className="work-tabs">
            <button className={tab.mode === "editor" ? "active" : ""} onClick={() => onChange({ mode: "editor" })}>
              Editor
            </button>
            <button
              className={tab.mode === "backtester" ? "active" : ""}
              onClick={() => onChange({ mode: "backtester" })}
            >
              Backtester
            </button>
          </div>
          <div className="work-body">
            {tab.mode === "editor" ? (
              <EditorView
                filename={tab.filename}
                source={tab.source}
                dirty={tab.dirty}
                meta={tab.meta}
                files={files}
                status={tab.editorStatus}
                onOpen={openFile}
                onNew={newFile}
                onChange={(v) => onChange({ source: v, dirty: true })}
                onSave={saveFile}
              />
            ) : (
              <BacktestView
                filename={tab.filename}
                symbols={symbols}
                chartSymbol={tab.symbol}
                parentRunId={tab.refine?.parentRunId ?? null}
                selectedRunId={tab.selectedRunId}
                onSelectRun={(id) => onChange({ selectedRunId: id })}
                onRunLaunched={onRunLaunched}
                onOverlay={(overlay) => onChange({ overlay })}
                onRefine={startRefine}
              />
            )}
          </div>
        </div>

        <div className="divider-v" onMouseDown={() => onDrag("v")} />

        <div className="pane-right">
          <ChatPanel
            filename={tab.filename}
            source={tab.source}
            logic={tab.logic}
            refine={tab.refine}
            onLogic={(logic) => onChange({ logic })}
            onOpenGenerated={openGenerated}
            onSaved={onFilesChange}
          />
        </div>
      </div>
    </>
  );
}
