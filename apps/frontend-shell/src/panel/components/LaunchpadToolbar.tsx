import { useState } from "react";

import type { LaunchpadSummary } from "../../types/contracts";
import type { PanelLaunchpadSnapshot, PanelSaveStatus, PanelWidgetDefinition, PanelWidgetType } from "../types";
import { SaveStatusBadge } from "./SaveStatusBadge";

export function LaunchpadToolbar(props: {
  summaries: LaunchpadSummary[];
  selectedId: string | null;
  defaultLaunchpadId: string | null;
  draft: PanelLaunchpadSnapshot | null;
  loading: boolean;
  saveStatus: PanelSaveStatus;
  saveError: string;
  widgetDefinitions: PanelWidgetDefinition[];
  widgetCount: number;
  maxWidgets: number;
  onSelect: (id: string) => void;
  onSave: () => void;
  onReload: () => void;
  onCreate: (name: string) => void;
  onRename: (name: string) => void;
  onDuplicate: (name?: string) => void;
  onDelete: () => void;
  onSetDefault: () => void;
  onAddWidget: (type: PanelWidgetType) => void;
}) {
  const {
    summaries,
    selectedId,
    defaultLaunchpadId,
    draft,
    loading,
    saveStatus,
    saveError,
    widgetDefinitions,
    widgetCount,
    maxWidgets,
    onSelect,
    onSave,
    onReload,
    onCreate,
    onRename,
    onDuplicate,
    onDelete,
    onSetDefault,
    onAddWidget
  } = props;

  const [widgetQuery, setWidgetQuery] = useState("");

  function handleCreate() {
    const name = window.prompt("Nome do novo launchpad", "Launchpad");
    if (!name) return;
    onCreate(name);
  }

  function handleRename() {
    if (!draft) return;
    const name = window.prompt("Renomear launchpad", draft.name);
    if (!name) return;
    onRename(name);
  }

  function handleDuplicate() {
    if (!draft) return;
    const name = window.prompt("Nome da copia", `${draft.name} (copia)`);
    if (name === null) return;
    onDuplicate(name || undefined);
  }

  function handleDelete() {
    if (!draft) return;
    const ok = window.confirm(`Excluir launchpad \"${draft.name}\"?`);
    if (!ok) return;
    onDelete();
  }

  function handleQuickAdd() {
    if (widgetCount >= maxWidgets) return;
    const query = widgetQuery.trim().toLowerCase();
    const match =
      widgetDefinitions.find((item) => item.type.toLowerCase() === query || item.title.toLowerCase() === query) ??
      widgetDefinitions.find((item) => item.title.toLowerCase().includes(query) || item.description.toLowerCase().includes(query)) ??
      (query ? null : widgetDefinitions[0]);
    if (!match) return;
    onAddWidget(match.type);
    setWidgetQuery("");
  }

  return (
    <section className="launchpad-toolbar card">
      <div className="launchpad-toolbar-inline">
        <div className="launchpad-toolbar-title">Launchpad</div>

        <label className="form-label launchpad-select-wrap compact">
          <select
            className="text-input"
            value={selectedId ?? ""}
            onChange={(event) => onSelect(event.target.value)}
            disabled={loading || summaries.length === 0}
            title="Selecionar launchpad"
          >
            {summaries.map((item) => (
              <option key={`launchpad-${item.id}`} value={item.id}>
                {item.name}
                {item.id === defaultLaunchpadId ? " (default)" : ""}
              </option>
            ))}
          </select>
        </label>

        <div className="launchpad-widget-add-row compact">
          <input
            className="text-input"
            list="launchpad-widget-options"
            value={widgetQuery}
            onChange={(event) => setWidgetQuery(event.target.value)}
            placeholder={`widget (${widgetCount}/${maxWidgets})`}
            disabled={loading || widgetCount >= maxWidgets}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                handleQuickAdd();
              }
            }}
          />
          <button type="button" className="news-font-btn" onClick={handleQuickAdd} disabled={loading || widgetCount >= maxWidgets}>
            +
          </button>
          <datalist id="launchpad-widget-options">
            {widgetDefinitions.map((def) => (
              <option key={`widget-suggest-${def.type}`} value={def.title} />
            ))}
          </datalist>
        </div>

        <div className="launchpad-toolbar-btn-row compact">
          <button type="button" className="primary-btn" onClick={onSave} disabled={!draft || loading}>
            Salvar
          </button>
          <button type="button" className="news-font-btn" onClick={onReload} disabled={!draft || loading}>
            Reload
          </button>
          <button type="button" className="news-font-btn" onClick={handleCreate} disabled={loading}>
            Novo
          </button>
          <button type="button" className="news-font-btn" onClick={handleRename} disabled={!draft || loading}>
            Renomear
          </button>
          <button type="button" className="news-font-btn" onClick={handleDuplicate} disabled={!draft || loading}>
            Duplicar
          </button>
          <button type="button" className="news-font-btn" onClick={onSetDefault} disabled={!draft || loading || draft.id === defaultLaunchpadId}>
            Default
          </button>
          <button type="button" className="news-font-btn" onClick={handleDelete} disabled={!draft || loading}>
            Excluir
          </button>
        </div>

        <SaveStatusBadge status={saveStatus} error={saveError} />
      </div>
    </section>
  );
}

