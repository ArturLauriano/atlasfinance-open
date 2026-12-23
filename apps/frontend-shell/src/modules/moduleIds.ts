import type { ModuleId } from "../types/contracts";

export type CanonicalModuleId = ModuleId;

const LEGACY_MODULE_ALIASES: Record<string, CanonicalModuleId> = {
  cotacoes: "market",
  fixedincome: "fixed-income",
  rendafixa: "fixed-income",
  chart: "grafico",
  charts: "grafico",
  graf: "grafico",
  macro: "fred",
  economia: "fred",
  noticias: "news",
  panel: "painel"
};

const CANONICAL_MODULES = new Set<CanonicalModuleId>([
  "simulador",
  "comparador",
  "market",
  "fixed-income",
  "grafico",
  "fred",
  "news",
  "painel",
  "help"
]);

export function canonicalizeModuleId(moduleId: string | null | undefined): CanonicalModuleId | null {
  const raw = String(moduleId ?? "").trim().toLowerCase();
  if (!raw) return null;
  if (CANONICAL_MODULES.has(raw as CanonicalModuleId)) {
    return raw as CanonicalModuleId;
  }
  return LEGACY_MODULE_ALIASES[raw] ?? null;
}
