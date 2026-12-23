import { Suspense, lazy } from "react";

import type { CanonicalModuleId } from "./moduleIds";

const SimulatorModule = lazy(async () => ({ default: (await import("./SimulatorModule")).SimulatorModule }));
const ComparatorModule = lazy(async () => ({ default: (await import("./ComparatorModule")).ComparatorModule }));
const MarketModule = lazy(async () => ({ default: (await import("./MarketModule")).MarketModule }));
const FixedIncomeModule = lazy(async () => ({ default: (await import("./FixedIncomeModule")).FixedIncomeModule }));
const GraphModule = lazy(async () => ({ default: (await import("./GraphModule")).GraphModule }));
const FredModule = lazy(async () => ({ default: (await import("./FredModule")).FredModule }));
const NewsModule = lazy(async () => ({ default: (await import("./NewsModule")).NewsModule }));
const PanelModule = lazy(async () => ({ default: (await import("./PanelModule")).PanelModule }));
const HelpModule = lazy(async () => ({ default: (await import("./HelpModule")).HelpModule }));

const componentByModuleId: Record<CanonicalModuleId, React.ComponentType> = {
  simulador: SimulatorModule,
  comparador: ComparatorModule,
  market: MarketModule,
  "fixed-income": FixedIncomeModule,
  grafico: GraphModule,
  fred: FredModule,
  news: NewsModule,
  painel: PanelModule,
  help: HelpModule
};

export function renderModuleById(moduleId: string) {
  const key = moduleId as CanonicalModuleId;
  const Component = componentByModuleId[key] ?? HelpModule;
  return (
    <Suspense fallback={<p className="muted-text">Carregando modulo...</p>}>
      <Component />
    </Suspense>
  );
}
