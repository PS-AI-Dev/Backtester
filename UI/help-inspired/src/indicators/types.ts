import type { Bar } from "../types";
import type { Series } from "./helpers";

export interface ParamSchema {
  name: string;
  label: string;
  default: number;
  min?: number;
  max?: number;
  step?: number;
}

export type OutputStyleType = "line" | "histogram";

export interface OutputSpec {
  name: string;
  label: string;
  color: string;
  type: OutputStyleType;
  lineWidth?: number;
  dashed?: boolean;
}

export interface OutputStyle {
  color: string;
  lineWidth?: number;
}

/** Everything needed to place an indicator on the chart: which pane, what params
 * it accepts, and how to compute its output series from bars. */
export interface IndicatorDefinition {
  kind: string;
  label: string;
  group: "Builtin" | "Custom";
  pane: "overlay" | "separate";
  params: ParamSchema[];
  outputs: OutputSpec[];
  /** Reference lines drawn on a separate pane, e.g. RSI's 30/70. */
  referenceLines?: number[];
  compute: (bars: Bar[], params: Record<string, number>) => Record<string, Series>;
}

/** A user-authored indicator: JS source + declared inputs, stored client-side.
 * `outputs` is a cache of the output names/colors/types derived from a self-test
 * run of `code` at save time, so the registry doesn't need sample bars to know
 * what the indicator draws. */
export interface CustomIndicatorDef {
  id: string;
  name: string;
  code: string;
  pane: "overlay" | "separate";
  params: ParamSchema[];
  outputs: OutputSpec[];
}

/** One indicator placed on a chart tab (persisted). */
export interface IndicatorInstance {
  id: string;
  kind: string; // builtin key, e.g. "SMA", or "custom:<CustomIndicatorDef.id>"
  params: Record<string, number>;
  overrides?: Record<string, OutputStyle>;
}
