import { BUILTINS } from "./builtins";
import { customDefinitionFrom, loadCustomDefs } from "./custom";
import type { IndicatorDefinition } from "./types";

export function listDefinitions(): IndicatorDefinition[] {
  return [...BUILTINS, ...loadCustomDefs().map(customDefinitionFrom)];
}

export function getDefinition(kind: string): IndicatorDefinition | undefined {
  if (kind.startsWith("custom:")) {
    const id = kind.slice("custom:".length);
    const def = loadCustomDefs().find((d) => d.id === id);
    return def ? customDefinitionFrom(def) : undefined;
  }
  return BUILTINS.find((d) => d.kind === kind);
}

export function defaultParams(def: IndicatorDefinition): Record<string, number> {
  return Object.fromEntries(def.params.map((p) => [p.name, p.default]));
}

export { BUILTINS } from "./builtins";
export { deleteCustomDef, loadCustomDefs, upsertCustomDef } from "./custom";
export type { IndicatorDefinition, IndicatorInstance, OutputSpec, OutputStyle, ParamSchema } from "./types";
