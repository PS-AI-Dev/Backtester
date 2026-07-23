import Editor from "@monaco-editor/react";
import { useMemo, useState } from "react";

import { deleteCustomDef, deriveOutputs, upsertCustomDef } from "../indicators/custom";
import type { CustomIndicatorDef, ParamSchema } from "../indicators/types";
import type { Bar } from "../types";

const STARTER_CODE = `function calc(bars, input) {
  const { close } = bars;
  const value = sma(close, input.length);
  return { value: { values: value, color: "#3987e5" } };
}`;

// Used only to self-test a script before a real symbol/bars are loaded.
function syntheticBars(): Bar[] {
  const out: Bar[] = [];
  let price = 100;
  for (let i = 0; i < 60; i++) {
    price += Math.sin(i / 5) * 0.5;
    out.push({ time: i * 86400, open: price, high: price + 1, low: price - 1, close: price + 0.3 });
  }
  return out;
}

function blankDraft(): CustomIndicatorDef {
  return {
    id: crypto.randomUUID(),
    name: "",
    code: STARTER_CODE,
    pane: "overlay",
    params: [{ name: "length", label: "Length", default: 20, min: 1, max: 500, step: 1 }],
    outputs: [],
  };
}

interface Props {
  bars: Bar[];
  onClose: () => void;
  /** Called after a definition is saved; the caller decides whether to also place an instance on the chart. */
  onSaved: (def: CustomIndicatorDef) => void;
}

export default function CustomIndicatorModal({ bars, onClose, onSaved }: Props) {
  const [defs, setDefs] = useState<CustomIndicatorDef[]>(() => {
    try {
      return JSON.parse(localStorage.getItem("hi-custom-indicators-v1") ?? "[]");
    } catch {
      return [];
    }
  });
  const [view, setView] = useState<"list" | "editor">(defs.length ? "list" : "editor");
  const [isNew, setIsNew] = useState(!defs.length);
  const [draft, setDraft] = useState<CustomIndicatorDef>(blankDraft);
  const [error, setError] = useState<string | null>(null);
  const testBars = useMemo(() => (bars.length >= 5 ? bars : syntheticBars()), [bars]);

  const startNew = () => {
    setDraft(blankDraft());
    setIsNew(true);
    setError(null);
    setView("editor");
  };
  const startEdit = (def: CustomIndicatorDef) => {
    setDraft(def);
    setIsNew(false);
    setError(null);
    setView("editor");
  };
  const remove = (id: string) => setDefs(deleteCustomDef(id));

  const setParam = (i: number, patch: Partial<ParamSchema>) =>
    setDraft((d) => ({ ...d, params: d.params.map((p, j) => (j === i ? { ...p, ...patch } : p)) }));
  const addParam = () =>
    setDraft((d) => ({ ...d, params: [...d.params, { name: `p${d.params.length + 1}`, label: "Param", default: 1 }] }));
  const removeParam = (i: number) => setDraft((d) => ({ ...d, params: d.params.filter((_, j) => j !== i) }));

  const save = () => {
    if (!draft.name.trim()) {
      setError("Name is required.");
      return;
    }
    const input = Object.fromEntries(draft.params.map((p) => [p.name, p.default]));
    try {
      const outputs = deriveOutputs(draft.code, testBars, input);
      const saved: CustomIndicatorDef = { ...draft, outputs };
      const next = upsertCustomDef(saved);
      setDefs(next);
      setError(null);
      onSaved(saved);
      setView("list");
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal custom-indicator-modal" onClick={(e) => e.stopPropagation()}>
        {view === "list" ? (
          <>
            <div className="modal-header">
              <h3>Custom indicators</h3>
              <button onClick={onClose}>×</button>
            </div>
            <div className="modal-body">
              {!defs.length && <div className="empty-state">No custom indicators yet.</div>}
              {defs.map((d) => (
                <div key={d.id} className="custom-ind-row">
                  <span className="name">{d.name}</span>
                  <span className="muted">{d.pane === "overlay" ? "overlay" : "separate pane"}</span>
                  <button onClick={() => onSaved(d)}>Add to chart</button>
                  <button onClick={() => startEdit(d)}>Edit</button>
                  <button onClick={() => remove(d.id)}>Delete</button>
                </div>
              ))}
              <button className="new-btn" onClick={startNew}>
                + New custom indicator
              </button>
            </div>
          </>
        ) : (
          <>
            <div className="modal-header">
              <h3>{isNew ? "New custom indicator" : `Edit "${draft.name}"`}</h3>
              <button onClick={onClose}>×</button>
            </div>
            <div className="modal-body editor-body">
              <div className="editor-fields">
                <label>
                  Name
                  <input value={draft.name} onChange={(e) => setDraft((d) => ({ ...d, name: e.target.value }))} />
                </label>
                <label>
                  Placement
                  <select
                    value={draft.pane}
                    onChange={(e) => setDraft((d) => ({ ...d, pane: e.target.value as "overlay" | "separate" }))}
                  >
                    <option value="overlay">Overlay on price</option>
                    <option value="separate">Separate pane</option>
                  </select>
                </label>
              </div>
              <div className="params-editor">
                <div className="params-header">Inputs</div>
                {draft.params.map((p, i) => (
                  <div key={i} className="param-row">
                    <input value={p.name} onChange={(e) => setParam(i, { name: e.target.value })} placeholder="name" />
                    <input value={p.label} onChange={(e) => setParam(i, { label: e.target.value })} placeholder="label" />
                    <input
                      type="number"
                      value={p.default}
                      onChange={(e) => setParam(i, { default: Number(e.target.value) })}
                      placeholder="default"
                    />
                    <button onClick={() => removeParam(i)}>×</button>
                  </div>
                ))}
                <button onClick={addParam}>+ Input</button>
              </div>
              <div className="code-editor-host">
                <Editor
                  height="220px"
                  language="javascript"
                  theme="vs-dark"
                  value={draft.code}
                  onChange={(v) => setDraft((d) => ({ ...d, code: v ?? "" }))}
                  options={{ minimap: { enabled: false }, fontSize: 13, scrollBeyondLastLine: false }}
                />
              </div>
              <p className="hint">
                Define <code>function calc(bars, input)</code> using <code>bars.open/high/low/close</code> and
                helpers <code>sma/ema/wma/rma/stdev/highest/lowest/trueRange/crossover/crossunder</code>. Return an
                object of named outputs: <code>{"{ line: { values, color } }"}</code>.
              </p>
              {error && <div className="status-bad">{error}</div>}
              <div className="editor-actions">
                <button onClick={() => setView(defs.length ? "list" : "editor")} disabled={!defs.length}>
                  Back
                </button>
                <button onClick={save}>Test &amp; Save</button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
