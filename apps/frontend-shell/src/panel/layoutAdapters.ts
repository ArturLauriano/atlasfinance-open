import type { Layout } from "react-grid-layout";

import type { LaunchpadCreateRequest, LaunchpadUpdateRequest } from "../types/contracts";
import {
  PANEL_GRID_COLS,
  PANEL_LAYOUT_KEY_LEGACY,
  type PanelLaunchpadSnapshot,
  type PanelWidget,
  type PanelWidgetType,
  createPanelWidget,
  toServerWidget
} from "./types";

type LegacyWidgetKind = "market" | "news" | "simulador" | "comparador" | "help" | "grafico";

interface LegacyPanelWidget {
  id?: string;
  kind?: LegacyWidgetKind;
  width?: number;
  height?: number;
}

const LEGACY_KIND_MAP: Partial<Record<LegacyWidgetKind, PanelWidgetType>> = {
  market: "markets",
  news: "news_list",
  grafico: "chart"
};

export function widgetsToGridLayout(widgets: PanelWidget[]): Layout[] {
  return widgets.map((widget) => ({
    i: widget.id,
    x: widget.layout.x,
    y: widget.layout.y,
    w: widget.layout.w,
    h: widget.layout.h,
    minW: widget.layout.min_w,
    minH: widget.layout.min_h,
    maxW: widget.layout.max_w ?? undefined,
    maxH: widget.layout.max_h ?? undefined
  }));
}

export function applyGridLayoutToWidgets(widgets: PanelWidget[], layout: readonly Layout[]): PanelWidget[] {
  const byId = new Map(layout.map((item) => [item.i, item] as const));
  return widgets.map((widget) => {
    const item = byId.get(widget.id);
    if (!item) return widget;
    return {
      ...widget,
      layout: {
        ...widget.layout,
        x: item.x,
        y: item.y,
        w: item.w,
        h: item.h,
        min_w: item.minW ?? widget.layout.min_w,
        min_h: item.minH ?? widget.layout.min_h,
        max_w: item.maxW ?? null,
        max_h: item.maxH ?? null
      }
    };
  });
}

export function buildDefaultLaunchpadWidgets(): PanelWidget[] {
  return [
    createPanelWidget("markets", { layout: { x: 0, y: 0, w: 6, h: 8, min_w: 4, min_h: 5, max_w: null, max_h: null } }),
    createPanelWidget("news_list", { layout: { x: 6, y: 0, w: 6, h: 8, min_w: 4, min_h: 5, max_w: null, max_h: null } }),
    createPanelWidget("chart", { layout: { x: 0, y: 8, w: 8, h: 8, min_w: 4, min_h: 6, max_w: null, max_h: null } }),
    createPanelWidget("news_tv", { layout: { x: 8, y: 8, w: 4, h: 6, min_w: 3, min_h: 4, max_w: null, max_h: null } })
  ];
}

export function createLaunchpadCreateRequestFromWidgets(name: string, widgets: PanelWidget[], setDefault = false): LaunchpadCreateRequest {
  return {
    name,
    description: null,
    set_default: setDefault,
    widgets: widgets.map(toServerWidget)
  };
}

export function createLaunchpadUpdateRequestFromDraft(draft: PanelLaunchpadSnapshot): LaunchpadUpdateRequest {
  return {
    expected_revision: draft.revision,
    name: draft.name,
    description: draft.description ?? null,
    is_default: draft.is_default,
    widgets: draft.widgets.map(toServerWidget)
  };
}

export function migrateLegacyPanelLayout(): PanelWidget[] | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(PANEL_LAYOUT_KEY_LEGACY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return null;
    const rows = parsed as LegacyPanelWidget[];
    const widgets: PanelWidget[] = [];
    let x = 0;
    let y = 0;
    for (const row of rows) {
      const type = LEGACY_KIND_MAP[String(row?.kind ?? "") as LegacyWidgetKind];
      if (!type) continue;
      const w = pxToGridW(Number(row?.width), type);
      const h = pxToGridH(Number(row?.height), type);
      const widget = createPanelWidget(type, {
        layout: { x, y, w, h, min_w: 2, min_h: 2, max_w: null, max_h: null }
      });
      widgets.push(widget);
      x += w;
      if (x >= PANEL_GRID_COLS) {
        x = 0;
        y += h;
      }
    }
    return widgets.length > 0 ? widgets : null;
  } catch {
    return null;
  }
}

function pxToGridW(width: number, type: PanelWidgetType): number {
  const fallback = type === "news_tv" ? 4 : type === "fixed_income" ? 8 : 6;
  if (!Number.isFinite(width) || width <= 0) return fallback;
  return Math.max(2, Math.min(PANEL_GRID_COLS, Math.round(width / 120)));
}

function pxToGridH(height: number, type: PanelWidgetType): number {
  const fallback = type === "news_tv" ? 6 : 8;
  if (!Number.isFinite(height) || height <= 0) return fallback;
  return Math.max(3, Math.min(24, Math.round(height / 70)));
}

