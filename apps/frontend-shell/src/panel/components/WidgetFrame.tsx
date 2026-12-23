import { useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties, ReactNode } from "react";

import {
  PANEL_LINK_GROUP_OPTIONS,
  type PanelLinkGroup,
  type PanelWidget,
  type PanelWidgetSize,
  type PanelWidgetUiPrefs
} from "../types";

export function WidgetFrame(props: {
  widget: PanelWidget;
  title: string;
  subtitle?: string | null;
  supportsLinkGroup: boolean;
  onLinkGroupChange: (group: PanelLinkGroup) => void;
  onDuplicate: () => void;
  onRemove: () => void;
  onReset: () => void;
  onSizeChange: (size: PanelWidgetSize) => void;
  uiPrefs: PanelWidgetUiPrefs;
  onUiPrefsPatch: (patch: Partial<PanelWidgetUiPrefs>) => void;
  menuLabel?: string;
  menuExtraContent?: ReactNode;
  children: ReactNode;
}) {
  const {
    widget,
    title,
    subtitle,
    supportsLinkGroup,
    onLinkGroupChange,
    onDuplicate,
    onRemove,
    onReset,
    onSizeChange,
    uiPrefs,
    onUiPrefsPatch,
    menuLabel = "...",
    menuExtraContent,
    children
  } = props;
  const bodyRef = useRef<HTMLDivElement | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    const target = bodyRef.current;
    if (!target || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (!entry) return;
      const width = Math.max(120, Math.round(entry.contentRect.width));
      const height = Math.max(120, Math.round(entry.contentRect.height));
      onSizeChange({ width, height });
    });
    observer.observe(target);
    return () => observer.disconnect();
  }, [onSizeChange]);

  useEffect(() => {
    if (!menuOpen) return;
    function handleClickOutside(event: MouseEvent) {
      const target = event.target as Node;
      if (menuRef.current && !menuRef.current.contains(target)) {
        setMenuOpen(false);
      }
    }
    window.addEventListener("mousedown", handleClickOutside);
    return () => window.removeEventListener("mousedown", handleClickOutside);
  }, [menuOpen]);

  const bodyStyle = useMemo(() => {
    const style: CSSProperties & { zoom?: number } = {};
    if (uiPrefs.zoom_pct !== 100) {
      style.zoom = uiPrefs.zoom_pct / 100;
    }
    return style;
  }, [uiPrefs.zoom_pct]);

  return (
    <div className="launchpad-widget-shell card">
      <header className="launchpad-widget-head">
        <div className="launchpad-widget-title-wrap">
          <div className="launchpad-widget-title">{widget.title || title}</div>
          {subtitle ? <div className="launchpad-widget-subtitle muted-text">{subtitle}</div> : null}
        </div>
        <div className="launchpad-widget-controls launchpad-widget-no-drag" onMouseDown={(event) => event.stopPropagation()}>
          {supportsLinkGroup ? (
            <label className="launchpad-link-select-wrap" title="Grupo de link (ticker)">
              <span>Link</span>
              <select
                className="launchpad-link-select"
                value={widget.link_group}
                onChange={(event) => onLinkGroupChange(event.target.value as PanelLinkGroup)}
              >
                {PANEL_LINK_GROUP_OPTIONS.map((option) => (
                  <option key={`${widget.id}-${option}`} value={option}>
                    {option}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          <div
            ref={menuRef}
            className="launchpad-widget-menu-wrap launchpad-widget-no-drag"
            onMouseDown={(event) => event.stopPropagation()}
          >
            <button type="button" className="news-font-btn" onClick={() => setMenuOpen((v) => !v)} title="Mais opcoes">
              {menuLabel}
            </button>
            {menuOpen ? (
              <div className="launchpad-widget-menu card">
                {menuExtraContent ? <div className="launchpad-widget-menu-section">{menuExtraContent}</div> : null}
                <div className="launchpad-widget-menu-section">
                  <div className="launchpad-widget-menu-section-title">Visual</div>
                <label className="form-label">
                  <span>Zoom</span>
                  <select
                    className="text-input"
                    value={String(uiPrefs.zoom_pct)}
                    onChange={(event) => onUiPrefsPatch({ zoom_pct: Number(event.target.value) })}
                  >
                    {[70, 80, 90, 100, 110, 125, 140].map((value) => (
                      <option key={`zoom-${widget.id}-${value}`} value={value}>
                        {value}%
                      </option>
                    ))}
                  </select>
                </label>
                <label className="form-label">
                  <span>Scroll</span>
                  <select
                    className="text-input"
                    value={uiPrefs.body_scrollbars}
                    onChange={(event) =>
                      onUiPrefsPatch({ body_scrollbars: event.target.value as PanelWidgetUiPrefs["body_scrollbars"] })
                    }
                  >
                    <option value="hidden">Oculto</option>
                    <option value="auto">Auto</option>
                  </select>
                </label>
                </div>
              </div>
            ) : null}
          </div>
          <button type="button" className="news-font-btn" onClick={onReset}>
            Reset
          </button>
          <button type="button" className="news-font-btn" onClick={onDuplicate}>
            Duplicar
          </button>
          <button type="button" className="news-font-btn" onClick={onRemove}>
            Fechar
          </button>
        </div>
      </header>
      <div
        ref={bodyRef}
        className={`launchpad-widget-body${uiPrefs.body_scrollbars === "auto" ? " body-scroll-auto" : " body-scroll-hidden"}`}
      >
        <div className="launchpad-widget-body-inner" style={bodyStyle}>
          {children}
        </div>
      </div>
    </div>
  );
}
