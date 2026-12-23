import { create } from "zustand";

import type { ModuleDescriptor, SimulatorFtRunResponse, ThemeMode } from "../types/contracts";
import { canonicalizeModuleId } from "../modules/moduleIds";

const THEME_KEY = "bbg_shell_theme";
const MODULE_KEY = "bbg_shell_active_module";

function getInitialTheme(): ThemeMode {
  const stored = localStorage.getItem(THEME_KEY);
  if (stored === "light" || stored === "dark" || stored === "terminal") {
    return stored;
  }
  return "dark";
}

interface AppState {
  theme: ThemeMode;
  activeModule: string;
  commandHistory: string[];
  modules: ModuleDescriptor[];
  simulatorCache: SimulatorCache | null;
  setTheme: (theme: ThemeMode) => void;
  setActiveModule: (moduleId: string) => void;
  pushCommandHistory: (cmd: string) => void;
  setModules: (modules: ModuleDescriptor[]) => void;
  setSimulatorCache: (payload: SimulatorCache | null) => void;
}

interface SimulatorAssetRow {
  identifier: string;
  name: string;
  asset_type: "funds" | "equities" | "etfs";
  weight: number;
  asset_class: string;
}

interface SimulatorCache {
  portfolioName: string;
  assets: SimulatorAssetRow[];
  startDate: string;
  initialValue: number;
  rebalanceMonthly: boolean;
  closedMonthOnly: boolean;
  data: SimulatorFtRunResponse | null;
}

export const useAppStore = create<AppState>((set) => ({
  theme: getInitialTheme(),
  activeModule: canonicalizeModuleId(localStorage.getItem(MODULE_KEY)) ?? "painel",
  commandHistory: [],
  modules: [],
  simulatorCache: null,
  setTheme: (theme) => {
    localStorage.setItem(THEME_KEY, theme);
    set({ theme });
  },
  setActiveModule: (moduleId) => {
    const canonical = canonicalizeModuleId(moduleId) ?? "painel";
    localStorage.setItem(MODULE_KEY, canonical);
    set({ activeModule: canonical });
  },
  pushCommandHistory: (cmd) =>
    set((state) => ({
      commandHistory: [cmd, ...state.commandHistory].slice(0, 20)
    })),
  setModules: (modules) => set({ modules }),
  setSimulatorCache: (payload) => set({ simulatorCache: payload })
}));
