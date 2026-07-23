import { useState } from "react";

import { defaultParams, getDefinition, listDefinitions } from "../indicators/registry";
import type { CustomIndicatorDef } from "../indicators/types";
import type { Bar, Indicator } from "../types";
import CustomIndicatorModal from "./CustomIndicatorModal";

const NEW_CUSTOM = "__new_custom__";

/** Param values in schema order, e.g. "20" or "12/26/9" — mirrors how TradingView
 * labels chips ("MACD 12/26/9"). */
function summarize(kind: string, params: Record<string, number>): string {
  const def = getDefinition(kind);
  if (!def) return kind;
  return def.params.map((p) => params[p.name] ?? p.default).join("/");
}

interface Props {
  indicators: Indicator[];
  bars: Bar[];
  onChange: (indicators: Indicator[]) => void;
}

export default function IndicatorBar({ indicators, bars, onChange }: Props) {
  const [refreshKey, setRefreshKey] = useState(0);
  const [modalOpen, setModalOpen] = useState(false);
  const [gearId, setGearId] = useState<string | null>(null);
  const defs = listDefinitions();
  void refreshKey; // forces re-render of `defs` after custom defs change

  const addInstance = (kind: string) => {
    const def = getDefinition(kind);
    if (!def) return;
    const inst: Indicator = { id: `${kind}-${Date.now()}`, kind, params: defaultParams(def) };
    onChange([...indicators, inst]);
  };

  const select = (value: string) => {
    if (value === NEW_CUSTOM) {
      setModalOpen(true);
      return;
    }
    if (value) addInstance(value);
  };

  const removeInstance = (id: string) => onChange(indicators.filter((i) => i.id !== id));

  const updateParams = (id: string, patch: Record<string, number>) =>
    onChange(indicators.map((i) => (i.id === id ? { ...i, params: { ...i.params, ...patch } } : i)));

  const updateColor = (id: string, outputName: string, color: string) =>
    onChange(
      indicators.map((i) =>
        i.id === id ? { ...i, overrides: { ...i.overrides, [outputName]: { ...i.overrides?.[outputName], color } } } : i,
      ),
    );

  const onCustomSaved = (def: CustomIndicatorDef) => {
    setRefreshKey((k) => k + 1);
    addInstance(`custom:${def.id}`);
    setModalOpen(false);
  };

  const builtins = defs.filter((d) => d.group === "Builtin");
  const customs = defs.filter((d) => d.group === "Custom");

  return (
    <>
      <select value="" onChange={(e) => select(e.target.value)}>
        <option value="">+ Indicator</option>
        <optgroup label="Builtin">
          {builtins.map((d) => (
            <option key={d.kind} value={d.kind}>
              {d.label}
            </option>
          ))}
        </optgroup>
        {customs.length > 0 && (
          <optgroup label="Custom">
            {customs.map((d) => (
              <option key={d.kind} value={d.kind}>
                {d.label}
              </option>
            ))}
          </optgroup>
        )}
        <option value={NEW_CUSTOM}>+ Custom indicator…</option>
      </select>
      {indicators.map((ind) => {
        const def = getDefinition(ind.kind);
        if (!def) return null;
        const dotColor = ind.overrides?.[def.outputs[0]?.name]?.color ?? def.outputs[0]?.color ?? "#888";
        return (
          <span key={ind.id} className="chip">
            <span className="dot" style={{ background: dotColor }} />
            {def.label} {summarize(ind.kind, ind.params)}
            <button onClick={() => setGearId(gearId === ind.id ? null : ind.id)}>⚙</button>
            <button onClick={() => removeInstance(ind.id)}>×</button>
            {gearId === ind.id && (
              <div className="ind-popover" onClick={(e) => e.stopPropagation()}>
                {def.params.map((p) => (
                  <label key={p.name}>
                    {p.label}
                    <input
                      type="number"
                      min={p.min}
                      max={p.max}
                      step={p.step ?? 1}
                      value={ind.params[p.name] ?? p.default}
                      onChange={(e) => updateParams(ind.id, { [p.name]: Number(e.target.value) })}
                    />
                  </label>
                ))}
                {def.outputs.map((o) => (
                  <label key={o.name}>
                    {o.label}
                    <input
                      type="color"
                      value={ind.overrides?.[o.name]?.color ?? o.color}
                      onChange={(e) => updateColor(ind.id, o.name, e.target.value)}
                    />
                  </label>
                ))}
                <button onClick={() => setGearId(null)}>Done</button>
              </div>
            )}
          </span>
        );
      })}
      {modalOpen && (
        <CustomIndicatorModal bars={bars} onClose={() => setModalOpen(false)} onSaved={onCustomSaved} />
      )}
    </>
  );
}
