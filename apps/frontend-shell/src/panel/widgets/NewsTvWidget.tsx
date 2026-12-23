import { useEffect, useRef, useState } from "react";

import type { PanelWidgetComponentBaseProps } from "../types";

const MARKETS_LIVE_FALLBACK_URL = "https://www.youtube.com/@markets/live";
const LIVE_FALLBACK_TIMEOUT_MS = 8000;

export function NewsTvWidget({
  state,
  size,
  onStatePatch
}: PanelWidgetComponentBaseProps<"news_tv">) {
  const [frameSrc, setFrameSrc] = useState<string>(state.url || MARKETS_LIVE_FALLBACK_URL);
  const [fallbackActive, setFallbackActive] = useState(false);
  const fallbackTimeoutRef = useRef<number | null>(null);

  function clearFallbackTimeout() {
    if (fallbackTimeoutRef.current !== null) {
      window.clearTimeout(fallbackTimeoutRef.current);
      fallbackTimeoutRef.current = null;
    }
  }

  function activateFallback() {
    clearFallbackTimeout();
    setFallbackActive(true);
    setFrameSrc(MARKETS_LIVE_FALLBACK_URL);
  }

  useEffect(() => {
    const next = state.url || MARKETS_LIVE_FALLBACK_URL;
    setFrameSrc(next);
    setFallbackActive(false);
    clearFallbackTimeout();
    if (next !== MARKETS_LIVE_FALLBACK_URL) {
      fallbackTimeoutRef.current = window.setTimeout(() => {
        activateFallback();
      }, LIVE_FALLBACK_TIMEOUT_MS);
    }
    return () => clearFallbackTimeout();
  }, [state.url]);

  const compact = size.width < 420 || size.height < 260 || state.mode === "compact";
  return (
    <div className="panel-widget-surface panel-tv-widget">
      <div className="panel-inline-toolbar">
        <label className="form-label">
          <span>Modo</span>
          <select
            className="text-input"
            value={state.mode}
            onChange={(event) => onStatePatch({ mode: event.target.value as "compact" | "full" })}
          >
            <option value="full">Full</option>
            <option value="compact">Compact</option>
          </select>
        </label>
      </div>
      {fallbackActive && <div className="muted-text">Stream principal indisponivel. Fallback aplicado.</div>}
      <div className={`panel-tv-frame-wrap ${compact ? "compact" : "full"}`}>
        {import.meta.env.VITE_ENABLE_EXTERNAL_MEDIA === "true" ? (<iframe
          title="Markets TV"
          src={frameSrc}
          className="panel-tv-frame"
          allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
          onLoad={clearFallbackTimeout}
          onError={activateFallback}
          allowFullScreen
        />) : <div className="muted-text">Vídeo externo desativado</div>}
      </div>
    </div>
  );
}
