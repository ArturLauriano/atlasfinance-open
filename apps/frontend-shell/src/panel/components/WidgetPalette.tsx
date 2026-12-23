import type { PanelWidgetDefinition, PanelWidgetType } from "../types";

export function WidgetPalette(props: {
  definitions: PanelWidgetDefinition[];
  onAddWidget: (type: PanelWidgetType) => void;
}) {
  const { definitions, onAddWidget } = props;
  return (
    <section className="launchpad-palette card">
      <div className="launchpad-palette-head">
        <h3>Widgets</h3>
        <p className="muted-text">Adicione blocos ao launchpad.</p>
      </div>
      <div className="launchpad-palette-grid">
        {definitions.map((def) => (
          <button
            key={`palette-${def.type}`}
            type="button"
            className="launchpad-palette-btn"
            onClick={() => onAddWidget(def.type)}
            title={def.description}
          >
            <span className="launchpad-palette-title">{def.title}</span>
            <small>{def.description}</small>
          </button>
        ))}
      </div>
    </section>
  );
}

