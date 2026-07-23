import type { Bar } from "../types";
import * as helpers from "./helpers";
import type { Series } from "./helpers";
import type { CustomIndicatorDef, IndicatorDefinition, OutputSpec } from "./types";

const STORAGE_KEY = "hi-custom-indicators-v1";

// Helper names exposed as top-level identifiers inside a custom indicator's `calc` body,
// e.g. `sma(close, input.length)` rather than `TA.sma(...)`.
const HELPER_NAMES = ["sma", "ema", "wma", "rma", "stdev", "highest", "lowest", "trueRange", "crossover", "crossunder"] as const;

export class CustomIndicatorError extends Error {}

export function loadCustomDefs(): CustomIndicatorDef[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

function saveCustomDefs(defs: CustomIndicatorDef[]) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(defs));
}

export function upsertCustomDef(def: CustomIndicatorDef): CustomIndicatorDef[] {
  const defs = loadCustomDefs();
  const i = defs.findIndex((d) => d.id === def.id);
  if (i >= 0) defs[i] = def;
  else defs.push(def);
  saveCustomDefs(defs);
  return defs;
}

export function deleteCustomDef(id: string): CustomIndicatorDef[] {
  const defs = loadCustomDefs().filter((d) => d.id !== id);
  saveCustomDefs(defs);
  return defs;
}

/** Raw per-output shape a `calc()` may return: either a plain values array, or
 * an object carrying display hints alongside the values. */
type RawOutput = Series | { values: Series; color?: string; type?: "line" | "histogram"; dashed?: boolean };

function evalCalc(code: string, bars: Bar[], input: Record<string, number>): Record<string, RawOutput> {
  const barsArg = {
    time: bars.map((b) => b.time),
    open: bars.map((b) => b.open),
    high: bars.map((b) => b.high),
    low: bars.map((b) => b.low),
    close: bars.map((b) => b.close),
  };
  const helperFns = HELPER_NAMES.map((n) => (helpers as unknown as Record<string, unknown>)[n]);
  let fn: (...args: unknown[]) => unknown;
  try {
    // eslint-disable-next-line no-new-func
    fn = new Function(...HELPER_NAMES, "bars", "input", `${code}\nreturn calc(bars, input);`) as (
      ...args: unknown[]
    ) => unknown;
  } catch (e) {
    throw new CustomIndicatorError(`Syntax error: ${(e as Error).message}`);
  }
  let result: unknown;
  try {
    result = fn(...helperFns, barsArg, input);
  } catch (e) {
    throw new CustomIndicatorError(`Runtime error: ${(e as Error).message}`);
  }
  if (!result || typeof result !== "object") {
    throw new CustomIndicatorError('calc(bars, input) must return an object, e.g. { line: { values, color } }');
  }
  return result as Record<string, RawOutput>;
}

/** Runs the indicator for real chart rendering — values only. */
export function runCustom(code: string, bars: Bar[], input: Record<string, number>): Record<string, Series> {
  const raw = evalCalc(code, bars, input);
  const out: Record<string, Series> = {};
  for (const [name, entry] of Object.entries(raw)) {
    const values = Array.isArray(entry) ? entry : entry?.values;
    if (!Array.isArray(values) || values.length !== bars.length) {
      throw new CustomIndicatorError(`Output "${name}" must be an array of length ${bars.length} (bars.length)`);
    }
    out[name] = values.map((v) => (typeof v === "number" && Number.isFinite(v) ? v : null));
  }
  return out;
}

const DEFAULT_COLORS = ["#3987e5", "#c98500", "#d55181", "#199e70", "#9085e9", "#e57373"];

/** Self-test used when saving a custom indicator: runs it once against sample bars
 * and derives the static output schema (names/colors/type) for the registry. */
export function deriveOutputs(code: string, sampleBars: Bar[], input: Record<string, number>): OutputSpec[] {
  const raw = evalCalc(code, sampleBars, input);
  const names = Object.keys(raw);
  if (!names.length) throw new CustomIndicatorError("calc(bars, input) returned no outputs");
  return names.map((name, i) => {
    const entry = raw[name];
    const styled = !Array.isArray(entry) ? entry : undefined;
    return {
      name,
      label: name,
      color: styled?.color ?? DEFAULT_COLORS[i % DEFAULT_COLORS.length],
      type: styled?.type ?? "line",
      lineWidth: 2,
      dashed: styled?.dashed ?? false,
    };
  });
}

export function customDefinitionFrom(def: CustomIndicatorDef): IndicatorDefinition {
  return {
    kind: `custom:${def.id}`,
    label: def.name,
    group: "Custom",
    pane: def.pane,
    params: def.params,
    outputs: def.outputs,
    compute: (bars, params) => runCustom(def.code, bars, params),
  };
}
