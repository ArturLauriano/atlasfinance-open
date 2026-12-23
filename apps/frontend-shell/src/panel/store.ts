import { create } from "zustand";
import type { Layout } from "react-grid-layout";

import {
  createLaunchpad as apiCreateLaunchpad,
  deleteLaunchpad as apiDeleteLaunchpad,
  duplicateLaunchpad as apiDuplicateLaunchpad,
  getLaunchpadById,
  getLaunchpads,
  setDefaultLaunchpad as apiSetDefaultLaunchpad,
  updateLaunchpad as apiUpdateLaunchpad
} from "../api/services/launchpads";
import type { LaunchpadSummary } from "../types/contracts";
import { clearLocalLaunchpadDraft, readLocalLaunchpadDraft } from "./autosave";
import {
  applyGridLayoutToWidgets,
  buildDefaultLaunchpadWidgets,
  createLaunchpadCreateRequestFromWidgets,
  createLaunchpadUpdateRequestFromDraft,
  migrateLegacyPanelLayout
} from "./layoutAdapters";
import type {
  PanelLaunchpadSnapshot,
  PanelLinkGroup,
  PanelLinkedAssetContext,
  PanelSaveStatus,
  PanelWidgetSize,
  PanelWidgetType
} from "./types";
import { coerceLaunchpadSnapshot, clonePanelWidget, createPanelWidget, defaultWidgetState, structuredCloneSafe } from "./types";
import { PANEL_MAX_WIDGETS } from "./types";

interface PanelStoreState {
  initialized: boolean;
  loading: boolean;
  error: string;
  saveStatus: PanelSaveStatus;
  saveError: string;
  summaries: LaunchpadSummary[];
  defaultLaunchpadId: string | null;
  selectedLaunchpadId: string | null;
  serverSnapshot: PanelLaunchpadSnapshot | null;
  draftSnapshot: PanelLaunchpadSnapshot | null;
  widgetSizes: Record<string, PanelWidgetSize>;
  linkContexts: Record<PanelLinkGroup, PanelLinkedAssetContext | null>;
  bootstrap: () => Promise<void>;
  refreshList: () => Promise<void>;
  selectLaunchpad: (launchpadId: string) => Promise<void>;
  reloadActive: () => Promise<void>;
  createLaunchpad: (name: string) => Promise<void>;
  duplicateActive: (name?: string) => Promise<void>;
  deleteActive: () => Promise<void>;
  setActiveDefault: () => Promise<void>;
  saveActive: () => Promise<void>;
  setDraftName: (name: string) => void;
  setDraftDescription: (description: string | null) => void;
  addWidget: (type: PanelWidgetType) => void;
  removeWidget: (widgetId: string) => void;
  duplicateWidget: (widgetId: string) => void;
  patchWidgetState: (widgetId: string, patch: Record<string, unknown>) => void;
  replaceWidgetState: (widgetId: string, nextState: unknown) => void;
  setWidgetLinkGroup: (widgetId: string, linkGroup: PanelLinkGroup) => void;
  resetWidgetState: (widgetId: string) => void;
  applyGridLayout: (layout: readonly Layout[]) => void;
  setWidgetSize: (widgetId: string, size: PanelWidgetSize) => void;
  publishLinkContext: (
    widgetId: string,
    group: PanelLinkGroup,
    ctx: Omit<PanelLinkedAssetContext, "emitted_at" | "source_widget_id">
  ) => void;
  clearSaveError: () => void;
}

function normalizeMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

function markDirty(state: PanelStoreState, nextDraft: PanelLaunchpadSnapshot | null): Partial<PanelStoreState> {
  return {
    draftSnapshot: nextDraft,
    saveStatus: nextDraft ? "dirty" : state.saveStatus,
    saveError: nextDraft ? "" : state.saveError
  };
}

function replaceSummary(summaries: LaunchpadSummary[], next: LaunchpadSummary): LaunchpadSummary[] {
  const exists = summaries.some((item) => item.id === next.id);
  const rows = exists ? summaries.map((item) => (item.id === next.id ? next : item)) : [...summaries, next];
  return rows.sort((a, b) => {
    if (a.is_default !== b.is_default) return a.is_default ? -1 : 1;
    return a.name.localeCompare(b.name);
  });
}

function summaryFromSnapshot(snapshot: PanelLaunchpadSnapshot): LaunchpadSummary {
  return {
    id: snapshot.id,
    name: snapshot.name,
    description: snapshot.description ?? null,
    is_default: snapshot.is_default,
    revision: snapshot.revision,
    widget_count: snapshot.widgets.length,
    updated_at: String(snapshot.updated_at)
  };
}

async function fetchAndCoerceLaunchpad(launchpadId: string): Promise<PanelLaunchpadSnapshot> {
  return coerceLaunchpadSnapshot(await getLaunchpadById(launchpadId));
}

async function loadOrCreateInitialLaunchpad(): Promise<{
  summaries: LaunchpadSummary[];
  defaultLaunchpadId: string | null;
  selectedId: string;
}> {
  const list = await getLaunchpads();
  const items = list.items ?? [];
  if (items.length > 0) {
    return {
      summaries: items,
      defaultLaunchpadId: list.default_launchpad_id ?? null,
      selectedId: list.default_launchpad_id ?? items[0].id
    };
  }

  const widgets = migrateLegacyPanelLayout() ?? buildDefaultLaunchpadWidgets();
  const created = await apiCreateLaunchpad(createLaunchpadCreateRequestFromWidgets("Default", widgets, true));
  const snapshot = coerceLaunchpadSnapshot(created);
  return {
    summaries: [summaryFromSnapshot(snapshot)],
    defaultLaunchpadId: snapshot.id,
    selectedId: snapshot.id
  };
}

export const usePanelStore = create<PanelStoreState>((set, get) => ({
  initialized: false,
  loading: false,
  error: "",
  saveStatus: "idle",
  saveError: "",
  summaries: [],
  defaultLaunchpadId: null,
  selectedLaunchpadId: null,
  serverSnapshot: null,
  draftSnapshot: null,
  widgetSizes: {},
  linkContexts: { off: null, A: null, B: null, C: null },

  bootstrap: async () => {
    if (get().loading) return;
    set({ loading: true, error: "" });
    try {
      const meta = await loadOrCreateInitialLaunchpad();
      const serverSnapshot = await fetchAndCoerceLaunchpad(meta.selectedId);
      const localDraft = readLocalLaunchpadDraft(meta.selectedId);
      const draftSnapshot = localDraft && localDraft.id === serverSnapshot.id ? localDraft : serverSnapshot;
      set({
        initialized: true,
        loading: false,
        summaries: meta.summaries,
        defaultLaunchpadId: meta.defaultLaunchpadId,
        selectedLaunchpadId: meta.selectedId,
        serverSnapshot,
        draftSnapshot,
        saveStatus: localDraft ? "dirty" : "idle",
        saveError: ""
      });
    } catch (err) {
      set({
        loading: false,
        error: normalizeMessage(err),
        initialized: true
      });
    }
  },

  refreshList: async () => {
    const list = await getLaunchpads();
    set({
      summaries: list.items ?? [],
      defaultLaunchpadId: list.default_launchpad_id ?? null
    });
  },

  selectLaunchpad: async (launchpadId: string) => {
    if (!launchpadId) return;
    set({ loading: true, error: "" });
    try {
      const serverSnapshot = await fetchAndCoerceLaunchpad(launchpadId);
      const localDraft = readLocalLaunchpadDraft(launchpadId);
      set({
        loading: false,
        selectedLaunchpadId: launchpadId,
        serverSnapshot,
        draftSnapshot: localDraft && localDraft.id === serverSnapshot.id ? localDraft : serverSnapshot,
        saveStatus: localDraft ? "dirty" : "idle",
        saveError: "",
        widgetSizes: {}
      });
    } catch (err) {
      set({ loading: false, error: normalizeMessage(err) });
    }
  },

  reloadActive: async () => {
    const id = get().selectedLaunchpadId;
    if (!id) return;
    set({ loading: true, error: "", saveError: "" });
    try {
      const serverSnapshot = await fetchAndCoerceLaunchpad(id);
      clearLocalLaunchpadDraft(id);
      set({
        loading: false,
        serverSnapshot,
        draftSnapshot: serverSnapshot,
        saveStatus: "idle",
        saveError: ""
      });
    } catch (err) {
      set({ loading: false, error: normalizeMessage(err) });
    }
  },

  createLaunchpad: async (name: string) => {
    const safeName = String(name || "").trim();
    if (!safeName) return;
    set({ loading: true, error: "" });
    try {
      const created = await apiCreateLaunchpad(createLaunchpadCreateRequestFromWidgets(safeName, buildDefaultLaunchpadWidgets(), false));
      const snapshot = coerceLaunchpadSnapshot(created);
      set((state) => ({
        loading: false,
        summaries: replaceSummary(state.summaries, summaryFromSnapshot(snapshot)),
        selectedLaunchpadId: snapshot.id,
        serverSnapshot: snapshot,
        draftSnapshot: snapshot,
        saveStatus: "idle",
        saveError: "",
        widgetSizes: {}
      }));
      await get().refreshList();
    } catch (err) {
      set({ loading: false, error: normalizeMessage(err) });
    }
  },

  duplicateActive: async (name?: string) => {
    const current = get().draftSnapshot;
    if (!current) return;
    set({ loading: true, error: "" });
    try {
      const created = await apiDuplicateLaunchpad(current.id, name ? { name } : undefined);
      const snapshot = coerceLaunchpadSnapshot(created);
      set((state) => ({
        loading: false,
        summaries: replaceSummary(state.summaries, summaryFromSnapshot(snapshot)),
        selectedLaunchpadId: snapshot.id,
        serverSnapshot: snapshot,
        draftSnapshot: snapshot,
        saveStatus: "idle",
        saveError: "",
        widgetSizes: {}
      }));
      await get().refreshList();
    } catch (err) {
      set({ loading: false, error: normalizeMessage(err) });
    }
  },

  deleteActive: async () => {
    const current = get().draftSnapshot;
    if (!current) return;
    set({ loading: true, error: "" });
    try {
      await apiDeleteLaunchpad(current.id);
      clearLocalLaunchpadDraft(current.id);
      const list = await getLaunchpads();
      const items = list.items ?? [];
      if (items.length === 0) {
        const created = await apiCreateLaunchpad(createLaunchpadCreateRequestFromWidgets("Default", buildDefaultLaunchpadWidgets(), true));
        const snapshot = coerceLaunchpadSnapshot(created);
        set({
          loading: false,
          summaries: [summaryFromSnapshot(snapshot)],
          defaultLaunchpadId: snapshot.id,
          selectedLaunchpadId: snapshot.id,
          serverSnapshot: snapshot,
          draftSnapshot: snapshot,
          saveStatus: "idle",
          saveError: "",
          widgetSizes: {}
        });
        return;
      }
      const nextId = list.default_launchpad_id ?? items[0].id;
      const snapshot = await fetchAndCoerceLaunchpad(nextId);
      set({
        loading: false,
        summaries: items,
        defaultLaunchpadId: list.default_launchpad_id ?? null,
        selectedLaunchpadId: nextId,
        serverSnapshot: snapshot,
        draftSnapshot: snapshot,
        saveStatus: "idle",
        saveError: "",
        widgetSizes: {}
      });
    } catch (err) {
      set({ loading: false, error: normalizeMessage(err) });
    }
  },

  setActiveDefault: async () => {
    const current = get().draftSnapshot;
    if (!current) return;
    try {
      const snapshot = coerceLaunchpadSnapshot(await apiSetDefaultLaunchpad(current.id));
      set((state) => ({
        defaultLaunchpadId: snapshot.id,
        summaries: state.summaries.map((item) => ({
          ...item,
          is_default: item.id === snapshot.id,
          revision: item.id === snapshot.id ? snapshot.revision : item.revision
        })),
        serverSnapshot: state.serverSnapshot?.id === snapshot.id ? snapshot : state.serverSnapshot,
        draftSnapshot:
          state.draftSnapshot?.id === snapshot.id
            ? { ...state.draftSnapshot, is_default: true, revision: snapshot.revision, updated_at: snapshot.updated_at }
            : state.draftSnapshot
      }));
    } catch (err) {
      set({ error: normalizeMessage(err) });
    }
  },

  saveActive: async () => {
    const state = get();
    const draft = state.draftSnapshot;
    const server = state.serverSnapshot;
    if (!draft || !server) return;
    if (state.saveStatus === "saving") return;
    set({ saveStatus: "saving", saveError: "" });
    try {
      const payload = createLaunchpadUpdateRequestFromDraft({
        ...draft,
        revision: server.revision
      });
      const updated = coerceLaunchpadSnapshot(await apiUpdateLaunchpad(draft.id, payload));
      clearLocalLaunchpadDraft(updated.id);
      set((current) => ({
        serverSnapshot: updated,
        draftSnapshot:
          current.draftSnapshot?.id === updated.id
            ? {
                ...current.draftSnapshot,
                revision: updated.revision,
                updated_at: updated.updated_at,
                is_default: updated.is_default,
                schema_version: updated.schema_version
              }
            : updated,
        saveStatus: "saved",
        saveError: "",
        summaries: replaceSummary(current.summaries, summaryFromSnapshot(updated)),
        defaultLaunchpadId: updated.is_default ? updated.id : current.defaultLaunchpadId
      }));
    } catch (err) {
      const message = normalizeMessage(err);
      set({
        saveStatus: message.includes("launchpad_revision_conflict") ? "conflict" : "error",
        saveError: message
      });
    }
  },

  setDraftName: (name: string) => {
    set((state) => {
      if (!state.draftSnapshot) return {};
      const next = { ...state.draftSnapshot, name };
      return markDirty(state, next);
    });
  },

  setDraftDescription: (description: string | null) => {
    set((state) => {
      if (!state.draftSnapshot) return {};
      const next = { ...state.draftSnapshot, description };
      return markDirty(state, next);
    });
  },

  addWidget: (type: PanelWidgetType) => {
    set((state) => {
      const draft = state.draftSnapshot;
      if (!draft) return {};
      if (draft.widgets.length >= PANEL_MAX_WIDGETS) return {};
      const nextY = Math.max(0, ...draft.widgets.map((w) => w.layout.y + w.layout.h));
      const widget = createPanelWidget(type, { layout: { y: nextY, x: 0 } });
      const next = { ...draft, widgets: [...draft.widgets, widget] };
      return markDirty(state, next);
    });
  },

  removeWidget: (widgetId: string) => {
    set((state) => {
      const draft = state.draftSnapshot;
      if (!draft) return {};
      const nextWidgets = draft.widgets.filter((widget) => widget.id !== widgetId);
      const next = { ...draft, widgets: nextWidgets.length > 0 ? nextWidgets : [createPanelWidget("markets")] };
      const nextSizes = { ...state.widgetSizes };
      delete nextSizes[widgetId];
      return { ...markDirty(state, next), widgetSizes: nextSizes };
    });
  },

  duplicateWidget: (widgetId: string) => {
    set((state) => {
      const draft = state.draftSnapshot;
      if (!draft) return {};
      if (draft.widgets.length >= PANEL_MAX_WIDGETS) return {};
      const source = draft.widgets.find((widget) => widget.id === widgetId);
      if (!source) return {};
      const clone = clonePanelWidget(source);
      const next = { ...draft, widgets: [...draft.widgets, clone] };
      return markDirty(state, next);
    });
  },

  patchWidgetState: (widgetId: string, patch: Record<string, unknown>) => {
    set((state) => {
      const draft = state.draftSnapshot;
      if (!draft) return {};
      let changed = false;
      const widgets = draft.widgets.map((widget) => {
        if (widget.id !== widgetId) return widget;
        changed = true;
        return {
          ...widget,
          state: ({ ...(widget.state as unknown as Record<string, unknown>), ...patch } as unknown) as typeof widget.state
        };
      });
      if (!changed) return {};
      return markDirty(state, { ...draft, widgets });
    });
  },

  replaceWidgetState: (widgetId: string, nextState: unknown) => {
    set((state) => {
      const draft = state.draftSnapshot;
      if (!draft) return {};
      let changed = false;
      const widgets = draft.widgets.map((widget) => {
        if (widget.id !== widgetId) return widget;
        changed = true;
        return { ...widget, state: structuredCloneSafe(nextState) as typeof widget.state };
      });
      if (!changed) return {};
      return markDirty(state, { ...draft, widgets });
    });
  },

  setWidgetLinkGroup: (widgetId: string, linkGroup: PanelLinkGroup) => {
    set((state) => {
      const draft = state.draftSnapshot;
      if (!draft) return {};
      let changed = false;
      const widgets = draft.widgets.map((widget) => {
        if (widget.id !== widgetId) return widget;
        if (widget.link_group === linkGroup) return widget;
        changed = true;
        return { ...widget, link_group: linkGroup };
      });
      if (!changed) return {};
      return markDirty(state, { ...draft, widgets });
    });
  },

  resetWidgetState: (widgetId: string) => {
    set((state) => {
      const draft = state.draftSnapshot;
      if (!draft) return {};
      let changed = false;
      const widgets = draft.widgets.map((widget) => {
        if (widget.id !== widgetId) return widget;
        changed = true;
        return { ...widget, state: defaultWidgetState(widget.type) };
      });
      if (!changed) return {};
      return markDirty(state, { ...draft, widgets });
    });
  },

  applyGridLayout: (layout: readonly Layout[]) => {
    set((state) => {
      const draft = state.draftSnapshot;
      if (!draft) return {};
      const widgets = applyGridLayoutToWidgets(draft.widgets, layout);
      return markDirty(state, { ...draft, widgets });
    });
  },

  setWidgetSize: (widgetId: string, size: PanelWidgetSize) => {
    set((state) => ({
      widgetSizes: {
        ...state.widgetSizes,
        [widgetId]: size
      }
    }));
  },

  publishLinkContext: (widgetId, group, ctx) => {
    if (group === "off") return;
    set((state) => ({
      linkContexts: {
        ...state.linkContexts,
        [group]: {
          ...ctx,
          emitted_at: new Date().toISOString(),
          source_widget_id: widgetId
        }
      }
    }));
  },

  clearSaveError: () => set({ saveError: "", error: "" })
}));
