import { useCallback, useEffect, useMemo } from "react";

import GridLayoutBase, { WidthProvider, type Layout } from "react-grid-layout";

import { widgetsToGridLayout } from "../panel/layoutAdapters";
import { usePanelAutosave } from "../panel/autosave";
import { LaunchpadToolbar } from "../panel/components/LaunchpadToolbar";
import { WidgetFrame } from "../panel/components/WidgetFrame";
import { PANEL_WIDGET_DEFINITION_LIST, PANEL_WIDGET_DEFINITIONS } from "../panel/registry";
import { usePanelStore } from "../panel/store";
import {
  PANEL_GRID_COLS,
  PANEL_MAX_WIDGETS,
  PANEL_ROW_HEIGHT,
  getWidgetUiPrefs,
  type PanelWidget
} from "../panel/types";

import "react-grid-layout/css/styles.css";
import "react-resizable/css/styles.css";

const GridLayout = WidthProvider(GridLayoutBase);

function WidgetRenderer(props: { widget: PanelWidget }) {
  const { widget } = props;
  const def = PANEL_WIDGET_DEFINITIONS[widget.type];
  const draft = usePanelStore((state) => state.draftSnapshot);
  const widgetSize = usePanelStore((state) => state.widgetSizes[widget.id]);
  const linkContexts = usePanelStore((state) => state.linkContexts);
  const patchWidgetState = usePanelStore((state) => state.patchWidgetState);
  const replaceWidgetState = usePanelStore((state) => state.replaceWidgetState);
  const setWidgetLinkGroup = usePanelStore((state) => state.setWidgetLinkGroup);
  const duplicateWidget = usePanelStore((state) => state.duplicateWidget);
  const removeWidget = usePanelStore((state) => state.removeWidget);
  const resetWidgetState = usePanelStore((state) => state.resetWidgetState);
  const setWidgetSize = usePanelStore((state) => state.setWidgetSize);
  const publishLinkContext = usePanelStore((state) => state.publishLinkContext);

  const current = draft?.widgets.find((row) => row.id === widget.id) ?? widget;
  const incomingContext =
    current.link_group === "off"
      ? null
      : (linkContexts[current.link_group] ?? null) && linkContexts[current.link_group]?.source_widget_id !== current.id
        ? linkContexts[current.link_group]
        : null;

  const Comp = def.component as any;
  const uiPrefs = getWidgetUiPrefs(current.state);

  const handleStatePatch = useCallback(
    (patch: Record<string, unknown>) => patchWidgetState(current.id, patch),
    [patchWidgetState, current.id]
  );
  const handleStateReplace = useCallback(
    (next: unknown) => replaceWidgetState(current.id, next),
    [replaceWidgetState, current.id]
  );
  const handlePublishContext = useCallback(
    (ctx: Record<string, unknown>) => publishLinkContext(current.id, current.link_group, ctx as any),
    [publishLinkContext, current.id, current.link_group]
  );

  const chartMenuExtra =
    current.type === "chart" ? (
      <>
        <div className="launchpad-widget-menu-section-title">Grafico</div>
        <label className="form-label">
          <span>Range</span>
          <select
            className="text-input"
            value={String((current.state as any).range ?? "1Y")}
            onChange={(event) => handleStatePatch({ range: event.target.value })}
          >
            {["1M", "3M", "6M", "1Y", "3Y", "5Y"].map((value) => (
              <option key={`range-${current.id}-${value}`} value={value}>
                {value}
              </option>
            ))}
          </select>
        </label>
        <label className="form-label">
          <span>Interval</span>
          <select
            className="text-input"
            value={String((current.state as any).interval ?? "1D")}
            onChange={(event) => handleStatePatch({ interval: event.target.value })}
          >
            {["1D", "1H", "15Min"].map((value) => (
              <option key={`interval-${current.id}-${value}`} value={value}>
                {value}
              </option>
            ))}
          </select>
        </label>
        <label className="form-label">
          <span>Feed</span>
          <select
            className="text-input"
            value={String((current.state as any).feed ?? "iex")}
            onChange={(event) => handleStatePatch({ feed: event.target.value })}
          >
            {["iex", "delayed_sip", "sip"].map((value) => (
              <option key={`feed-${current.id}-${value}`} value={value}>
                {value}
              </option>
            ))}
          </select>
        </label>
        <label className="form-label">
          <span>Estilo</span>
          <select
            className="text-input"
            value={String((current.state as any).chart_style ?? "line")}
            onChange={(event) => handleStatePatch({ chart_style: event.target.value })}
          >
            <option value="line">Line</option>
            <option value="area">Area</option>
            <option value="candles">Candles</option>
          </select>
        </label>
      </>
    ) : null;

  return (
    <WidgetFrame
      widget={current}
      title={def.title}
      subtitle={def.description}
      supportsLinkGroup={def.supportsLinkGroup}
      onLinkGroupChange={(group) => setWidgetLinkGroup(current.id, group)}
      onDuplicate={() => duplicateWidget(current.id)}
      onRemove={() => removeWidget(current.id)}
      onReset={() => resetWidgetState(current.id)}
      onSizeChange={(size) => setWidgetSize(current.id, size)}
      uiPrefs={uiPrefs}
      onUiPrefsPatch={(patch) =>
        patchWidgetState(current.id, {
          ui: {
            ...uiPrefs,
            ...patch
          }
        })
      }
      menuLabel="Opcoes"
      menuExtraContent={chartMenuExtra}
    >
      <Comp
        widget={current}
        state={current.state}
        size={widgetSize ?? { width: 420, height: 320 }}
        incomingContext={incomingContext}
        onStatePatch={handleStatePatch}
        onStateReplace={handleStateReplace}
        onPublishContext={handlePublishContext}
      />
    </WidgetFrame>
  );
}

export function PanelModule() {
  const initialized = usePanelStore((state) => state.initialized);
  const loading = usePanelStore((state) => state.loading);
  const error = usePanelStore((state) => state.error);
  const saveStatus = usePanelStore((state) => state.saveStatus);
  const saveError = usePanelStore((state) => state.saveError);
  const summaries = usePanelStore((state) => state.summaries);
  const defaultLaunchpadId = usePanelStore((state) => state.defaultLaunchpadId);
  const selectedLaunchpadId = usePanelStore((state) => state.selectedLaunchpadId);
  const draft = usePanelStore((state) => state.draftSnapshot);

  const bootstrap = usePanelStore((state) => state.bootstrap);
  const selectLaunchpad = usePanelStore((state) => state.selectLaunchpad);
  const saveActive = usePanelStore((state) => state.saveActive);
  const reloadActive = usePanelStore((state) => state.reloadActive);
  const createLaunchpad = usePanelStore((state) => state.createLaunchpad);
  const duplicateActive = usePanelStore((state) => state.duplicateActive);
  const deleteActive = usePanelStore((state) => state.deleteActive);
  const setActiveDefault = usePanelStore((state) => state.setActiveDefault);
  const setDraftName = usePanelStore((state) => state.setDraftName);
  const applyGridLayout = usePanelStore((state) => state.applyGridLayout);
  const addWidget = usePanelStore((state) => state.addWidget);

  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);

  useEffect(
    () => () => {
      if (usePanelStore.getState().saveStatus === "dirty") {
        void usePanelStore.getState().saveActive();
      }
    },
    []
  );

  usePanelAutosave({
    draft,
    saveStatus,
    onAutosave: async () => {
      if (usePanelStore.getState().saveStatus !== "dirty") return;
      await usePanelStore.getState().saveActive();
    }
  });

  const layout = useMemo(() => widgetsToGridLayout(draft?.widgets ?? []), [draft?.widgets]);

  async function handleSelectLaunchpad(id: string) {
    if (!id || id === selectedLaunchpadId) return;
    if (usePanelStore.getState().saveStatus === "dirty") {
      await saveActive();
    }
    await selectLaunchpad(id);
  }

  function handleLayoutChange(next: Layout[]) {
    applyGridLayout(next);
  }

  if (!initialized && loading) {
    return <p>Carregando launchpads...</p>;
  }

  return (
    <section className="launchpad-shell">
      <LaunchpadToolbar
        summaries={summaries}
        selectedId={selectedLaunchpadId}
        defaultLaunchpadId={defaultLaunchpadId}
        draft={draft}
        loading={loading}
        saveStatus={saveStatus}
        saveError={saveError}
        widgetDefinitions={PANEL_WIDGET_DEFINITION_LIST}
        widgetCount={draft?.widgets.length ?? 0}
        maxWidgets={PANEL_MAX_WIDGETS}
        onSelect={(id) => void handleSelectLaunchpad(id)}
        onSave={() => void saveActive()}
        onReload={() => void reloadActive()}
        onCreate={(name) => void createLaunchpad(name)}
        onRename={(name) => setDraftName(name)}
        onDuplicate={(name) => void duplicateActive(name)}
        onDelete={() => void deleteActive()}
        onSetDefault={() => void setActiveDefault()}
        onAddWidget={addWidget}
      />

      {error ? <p className="error-text">{error}</p> : null}

      <div className="launchpad-main-grid">
        <section className="launchpad-workspace card">
          {!draft ? (
            <p>Selecione um launchpad.</p>
          ) : (
            <div className="launchpad-grid-wrap">
              <GridLayout
                className="atlas-launchpad-grid"
                layout={layout}
                cols={PANEL_GRID_COLS}
                rowHeight={PANEL_ROW_HEIGHT}
                margin={[10, 10]}
                containerPadding={[0, 0]}
                draggableHandle=".launchpad-widget-head"
                draggableCancel=".launchpad-widget-no-drag, .launchpad-widget-no-drag *"
                compactType={null}
                verticalCompact={false}
                isResizable
                isDraggable
                preventCollision
                onDragStop={(_layout, _oldItem, _newItem, _placeholder, event, element) => {
                  void event;
                  void element;
                  handleLayoutChange(_layout);
                }}
                onResizeStop={(_layout, _oldItem, _newItem, _placeholder, event, element) => {
                  void event;
                  void element;
                  handleLayoutChange(_layout);
                }}
              >
                {draft.widgets.map((item) => (
                  <div key={item.id}>
                    <WidgetRenderer widget={item} />
                  </div>
                ))}
              </GridLayout>
            </div>
          )}
        </section>
      </div>
    </section>
  );
}
