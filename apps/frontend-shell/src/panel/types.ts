import type {
  ChartAssetType,
  ChartFeed,
  ChartInstrumentRequest,
  ChartInterval,
  ChartRange,
  FixedIncomeBondType,
  LaunchpadLinkGroup,
  LaunchpadSnapshot,
  LaunchpadWidgetInstance,
  LaunchpadWidgetLayout,
  LaunchpadWidgetType
} from "../types/contracts";

export type PanelWidgetType = LaunchpadWidgetType;
export type PanelLinkGroup = LaunchpadLinkGroup;
export type PanelSaveStatus = "idle" | "dirty" | "saving" | "saved" | "error" | "conflict";
export const PANEL_MAX_WIDGETS = 6;

export interface PanelWidgetUiPrefs {
  zoom_pct: number;
  body_scrollbars: "hidden" | "auto";
}

export interface PanelWidgetSize {
  width: number;
  height: number;
}

export interface PanelLinkedAssetContext {
  asset_type: ChartAssetType | "fixed_income";
  identifier: string;
  bond_type?: FixedIncomeBondType;
  source_hint?: ChartInstrumentRequest["source_hint"] extends infer T ? Exclude<T, null> : never;
  label?: string;
  emitted_at: string;
  source_widget_id?: string;
}

export interface PanelChartWidgetState {
  ui?: PanelWidgetUiPrefs;
  query: string;
  selected: ChartInstrumentRequest | null;
  selected_label: string | null;
  range: ChartRange;
  interval: ChartInterval;
  feed: ChartFeed;
  chart_style: "line" | "area" | "candles";
  visible_range: { from: string; to: string } | null;
}

export interface PanelNewsListWidgetState {
  ui?: PanelWidgetUiPrefs;
  tab: "highlights" | "all";
  category_filters: string[];
  page: number;
  search: string;
  selected_url: string | null;
}

export interface PanelNewsTvWidgetState {
  ui?: PanelWidgetUiPrefs;
  preset: "markets_live";
  mode: "compact" | "full";
  url: string;
}

export interface PanelMarketsWidgetState {
  ui?: PanelWidgetUiPrefs;
  tab: "indices" | "commodities" | "movers" | "bonds";
  indices_region: "global" | "americas" | "europeandafrica" | "asiapacific";
  movers_ranking_set: string;
  bonds_region: "US" | "UK" | "EUR" | "JP";
  selected_identifier: string | null;
}

export interface PanelFixedIncomeWidgetState {
  ui?: PanelWidgetUiPrefs;
  bond_type: FixedIncomeBondType;
  q: string;
  issuer_name: string;
  sort: string;
  sort_order: "asc" | "desc";
  selected_identifier: string | null;
  chart_mode: "yield" | "price";
  watchlist: string[];
}

export interface PanelWidgetStateMap {
  chart: PanelChartWidgetState;
  news_list: PanelNewsListWidgetState;
  news_tv: PanelNewsTvWidgetState;
  markets: PanelMarketsWidgetState;
  fixed_income: PanelFixedIncomeWidgetState;
}

export type PanelWidgetState = PanelWidgetStateMap[PanelWidgetType];
export type PanelWidgetStateFor<T extends PanelWidgetType> = PanelWidgetStateMap[T];

export interface PanelWidget extends Omit<LaunchpadWidgetInstance, "state" | "type" | "layout"> {
  type: PanelWidgetType;
  layout: LaunchpadWidgetLayout;
  state: PanelWidgetState;
}

export interface PanelLaunchpadSnapshot extends Omit<LaunchpadSnapshot, "widgets"> {
  widgets: PanelWidget[];
}

export interface PanelWidgetComponentBaseProps<T extends PanelWidgetType> {
  widget: PanelWidget;
  state: PanelWidgetStateFor<T>;
  size: PanelWidgetSize;
  incomingContext: PanelLinkedAssetContext | null;
  onStatePatch: (patch: Partial<PanelWidgetStateFor<T>>) => void;
  onStateReplace: (next: PanelWidgetStateFor<T>) => void;
  onPublishContext: (ctx: Omit<PanelLinkedAssetContext, "emitted_at" | "source_widget_id">) => void;
}

export type PanelWidgetComponent<T extends PanelWidgetType> = (props: PanelWidgetComponentBaseProps<T>) => JSX.Element;

export interface PanelWidgetDefinition<T extends PanelWidgetType = PanelWidgetType> {
  type: T;
  title: string;
  description: string;
  defaultLayout: LaunchpadWidgetLayout;
  supportsLinkGroup: boolean;
  component: PanelWidgetComponent<any>;
}

export const PANEL_LAYOUT_KEY_LEGACY = "bbg_panel_layout_v1";
export const PANEL_DRAFT_KEY_PREFIX = "atlas.launchpad.draft.";
export const PANEL_GRID_COLS = 12;
export const PANEL_ROW_HEIGHT = 34;

export const PANEL_LINK_GROUP_OPTIONS: PanelLinkGroup[] = ["off", "A", "B", "C"];

export const PANEL_WIDGET_LABELS: Record<PanelWidgetType, string> = {
  chart: "Grafico",
  news_list: "Noticias",
  news_tv: "TV",
  markets: "Markets",
  fixed_income: "Fixed Income"
};

export const PANEL_WIDGET_TYPE_OPTIONS: Array<{ value: PanelWidgetType; label: string }> = (
  Object.keys(PANEL_WIDGET_LABELS) as PanelWidgetType[]
).map((value) => ({ value, label: PANEL_WIDGET_LABELS[value] }));

export function createDefaultWidgetLayout(
  partial?: Partial<LaunchpadWidgetLayout>,
  defaults?: Partial<LaunchpadWidgetLayout>
): LaunchpadWidgetLayout {
  const base: LaunchpadWidgetLayout = {
    x: 0,
    y: 0,
    w: 4,
    h: 4,
    min_w: 2,
    min_h: 2,
    max_w: null,
    max_h: null
  };
  return { ...base, ...(defaults ?? {}), ...(partial ?? {}) };
}

export function makePanelWidgetId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `widget-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
}

export function defaultWidgetState(type: PanelWidgetType): PanelWidgetState {
  const ui: PanelWidgetUiPrefs = {
    zoom_pct: 100,
    body_scrollbars: "hidden"
  };
  switch (type) {
    case "chart":
      return {
        ui,
        query: "",
        selected: { asset_type: "etfs", identifier: "IVV" },
        selected_label: "IVV",
        range: "1Y",
        interval: "1D",
        feed: "iex",
        chart_style: "line",
        visible_range: null
      };
    case "news_list":
      return {
        ui,
        tab: "highlights",
        category_filters: [],
        page: 1,
        search: "",
        selected_url: null
      };
    case "news_tv":
      return {
        ui,
        preset: "markets_live",
        mode: "full",
        url: "https://www.youtube.com/embed/live_stream?channel=UCIALMKvObZNtJ6AmdCLP7Lg"
      };
    case "markets":
      return {
        ui,
        tab: "indices",
        indices_region: "global",
        movers_ranking_set: "SP500",
        bonds_region: "US",
        selected_identifier: null
      };
    case "fixed_income":
      return {
        ui,
        bond_type: "CA",
        q: "",
        issuer_name: "",
        sort: "lastTradeDate",
        sort_order: "desc",
        selected_identifier: null,
        chart_mode: "yield",
        watchlist: []
      };
  }
}

export function getWidgetUiPrefs(state: unknown): PanelWidgetUiPrefs {
  const raw = (state && typeof state === "object" ? (state as Record<string, unknown>).ui : null) as
    | Record<string, unknown>
    | null;
  const zoomRaw = Number(raw?.zoom_pct);
  const zoom_pct = Number.isFinite(zoomRaw) ? Math.max(60, Math.min(160, Math.round(zoomRaw))) : 100;
  const body_scrollbars = raw?.body_scrollbars === "auto" ? "auto" : "hidden";
  return { zoom_pct, body_scrollbars };
}

function isObjectRecord(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object" && !Array.isArray(value);
}

export function coerceWidgetState<T extends PanelWidgetType>(type: T, value: unknown): PanelWidgetStateFor<T> {
  const defaults = defaultWidgetState(type) as unknown as Record<string, unknown>;
  if (!isObjectRecord(value)) {
    return defaults as unknown as PanelWidgetStateFor<T>;
  }
  return { ...defaults, ...value } as unknown as PanelWidgetStateFor<T>;
}

export function coerceWidgetLayout(value: unknown, defaults?: Partial<LaunchpadWidgetLayout>): LaunchpadWidgetLayout {
  const raw = isObjectRecord(value) ? value : {};
  const base = createDefaultWidgetLayout(undefined, defaults);
  const out: LaunchpadWidgetLayout = {
    ...base,
    x: clampInt(raw.x, base.x, 0, 200),
    y: clampInt(raw.y, base.y, 0, 999),
    w: clampInt(raw.w, base.w, 1, PANEL_GRID_COLS),
    h: clampInt(raw.h, base.h, 1, 60),
    min_w: clampInt(raw.min_w, base.min_w, 1, PANEL_GRID_COLS),
    min_h: clampInt(raw.min_h, base.min_h, 1, 60),
    max_w: raw.max_w === null || raw.max_w === undefined ? null : clampInt(raw.max_w, PANEL_GRID_COLS, 1, PANEL_GRID_COLS),
    max_h: raw.max_h === null || raw.max_h === undefined ? null : clampInt(raw.max_h, 60, 1, 120)
  };
  out.w = Math.max(out.w, out.min_w);
  out.h = Math.max(out.h, out.min_h);
  return out;
}

function clampInt(value: unknown, fallback: number, min: number, max: number): number {
  const num = Number(value);
  if (!Number.isFinite(num)) return fallback;
  return Math.max(min, Math.min(max, Math.floor(num)));
}

type CreatePanelWidgetPartial = Partial<Omit<PanelWidget, "layout" | "state">> & {
  layout?: Partial<LaunchpadWidgetLayout>;
  state?: unknown;
};

export function createPanelWidget(type: PanelWidgetType, partial?: CreatePanelWidgetPartial): PanelWidget {
  const baseLayoutDefaults: Record<PanelWidgetType, Partial<LaunchpadWidgetLayout>> = {
    chart: { w: 6, h: 8, min_w: 4, min_h: 6 },
    news_list: { w: 6, h: 8, min_w: 4, min_h: 5 },
    news_tv: { w: 4, h: 6, min_w: 3, min_h: 4 },
    markets: { w: 6, h: 8, min_w: 4, min_h: 5 },
    fixed_income: { w: 8, h: 9, min_w: 5, min_h: 6 }
  };
  const id = String(partial?.id || makePanelWidgetId());
  const title = partial?.title ?? null;
  const link_group = (partial?.link_group as PanelLinkGroup | undefined) ?? "off";
  const state_version = Number(partial?.state_version ?? 1) || 1;
  return {
    id,
    type,
    title,
    link_group,
    state_version,
    layout: coerceWidgetLayout(partial?.layout, baseLayoutDefaults[type]),
    state: coerceWidgetState(type, partial?.state)
  };
}

export function clonePanelWidget(widget: PanelWidget): PanelWidget {
  return {
    ...widget,
    id: makePanelWidgetId(),
    layout: { ...widget.layout, y: (widget.layout.y ?? 0) + 1 },
    state: structuredCloneSafe(widget.state) as PanelWidgetState
  };
}

export function coerceLaunchpadSnapshot(snapshot: LaunchpadSnapshot): PanelLaunchpadSnapshot {
  return {
    ...snapshot,
    widgets: (snapshot.widgets ?? []).map((widget) => createPanelWidget(widget.type, widget as unknown as PanelWidget))
  };
}

export function toServerWidget(widget: PanelWidget): LaunchpadWidgetInstance {
  return {
    id: widget.id,
    type: widget.type,
    title: widget.title ?? null,
    link_group: widget.link_group,
    state_version: widget.state_version ?? 1,
    layout: widget.layout,
    state: structuredCloneSafe(widget.state) as unknown as Record<string, unknown>
  };
}

export function toServerSnapshotDraft(
  snapshot: PanelLaunchpadSnapshot
): Omit<LaunchpadSnapshot, "created_at" | "updated_at"> & { created_at: string; updated_at: string } {
  return {
    ...snapshot,
    created_at: String(snapshot.created_at),
    updated_at: String(snapshot.updated_at),
    widgets: snapshot.widgets.map(toServerWidget)
  };
}

export function structuredCloneSafe<T>(value: T): T {
  if (typeof structuredClone === "function") {
    return structuredClone(value);
  }
  return JSON.parse(JSON.stringify(value)) as T;
}

export function panelDraftStorageKey(launchpadId: string): string {
  return `${PANEL_DRAFT_KEY_PREFIX}${launchpadId}.v1`;
}
