import { type CSSProperties, type MouseEvent as ReactMouseEvent, useEffect, useMemo, useRef, useState } from "react";

import { getNews } from "../api/services";
import type { NewsItem } from "../types/contracts";
import { QuotesModule } from "./QuotesModule";

const REFRESH_MS = 30000;
const SAVED_NEWS_KEY = "bbg_saved_news_urls";
const READ_NEWS_KEY = "bbg_read_news_urls";
const NEWS_FONT_SCALE_KEY = "atlas_news_font_scale";
const NEWS_COLUMN_WIDTHS_KEY = "atlas_news_column_widths";
const MARKETS_LIVE_FALLBACK_URL = "https://www.youtube.com/@markets/live";
const MARKETS_LIVE_PRIMARY_EMBED_URL = "https://www.youtube.com/embed/live_stream?channel=UCIALMKvObZNtJ6AmdCLP7Lg";
const MARKETS_LIVE_SECONDARY_EMBED_URL = "https://www.youtube.com/embed/iEpJwprxDdk";
const LIVE_FALLBACK_TIMEOUT_MS = 10000;

type NewsCategory = "markets" | "world" | "economy" | "politics" | "other";
type NewsColumnKey = "headline" | "category" | "source" | "time" | "save";

const NEWS_FONT_MIN = 80;
const NEWS_FONT_MAX = 130;
const NEWS_COLUMN_DEFAULT_WIDTHS: Record<NewsColumnKey, number> = {
  headline: 420,
  category: 138,
  source: 128,
  time: 72,
  save: 92
};
const NEWS_COLUMN_MIN_WIDTHS: Record<NewsColumnKey, number> = {
  headline: 220,
  category: 100,
  source: 100,
  time: 64,
  save: 78
};

const NEWS_CATEGORY_ORDER: NewsCategory[] = ["markets", "world", "economy", "politics", "other"];

const NEWS_CATEGORY_LABELS: Record<NewsCategory, string> = {
  markets: "Markets",
  world: "World",
  economy: "Social Economy",
  politics: "Social Politics",
  other: "Other"
};

function normalizeCategory(item: NewsItem): NewsCategory {
  const category = String(item.category ?? "").toLowerCase();
  if (category.includes("market")) return "markets";
  if (category.includes("world")) return "world";
  if (category.includes("econom")) return "economy";
  if (category.includes("politic")) return "politics";

  const tags = item.tags.map((tag) => String(tag).toLowerCase());
  if (tags.some((tag) => tag.includes("market"))) return "markets";
  if (tags.some((tag) => tag.includes("world"))) return "world";
  if (tags.some((tag) => tag.includes("econom"))) return "economy";
  if (tags.some((tag) => tag.includes("politic"))) return "politics";
  return "other";
}

function categoryLabel(category: NewsCategory): string {
  return NEWS_CATEGORY_LABELS[category] ?? category;
}

function newsIdentity(item: NewsItem): string {
  const parts = [item.url ?? "", item.guid ?? "", item.headline ?? "", item.published_at ?? ""];
  return parts.find((part) => String(part).trim()) ?? JSON.stringify(parts);
}

function newsSaveKey(item: NewsItem): string {
  return String(item.url || item.guid || newsIdentity(item));
}

function formatPublishedAtCompact(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function compactSummary(value: string | null | undefined, maxChars = 170): string {
  const normalized = String(value ?? "").trim().replace(/\s+/g, " ");
  if (!normalized) return "";
  if (normalized.length <= maxChars) return normalized;
  return `${normalized.slice(0, maxChars - 1)}...`;
}

function clampNumber(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function buildYoutubeEmbedUrl(url: string): string {
  const raw = String(url || "").trim();
  if (!raw) return raw;
  try {
    const parsed = new URL(raw);
    parsed.searchParams.set("autoplay", "1");
    parsed.searchParams.set("mute", "1");
    parsed.searchParams.set("playsinline", "1");
    parsed.searchParams.set("rel", "0");
    parsed.searchParams.set("enablejsapi", "1");
    if (typeof window !== "undefined" && window.location?.origin) {
      parsed.searchParams.set("origin", window.location.origin);
    }
    return parsed.toString();
  } catch {
    return raw;
  }
}

function parseYoutubePlayerMessage(data: unknown): Record<string, unknown> | null {
  if (data && typeof data === "object" && !Array.isArray(data)) {
    return data as Record<string, unknown>;
  }
  if (typeof data !== "string") return null;
  try {
    const parsed = JSON.parse(data);
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      return parsed as Record<string, unknown>;
    }
  } catch {
    return null;
  }
  return null;
}

function loadSavedNewsKeys(): string[] {
  try {
    const raw = localStorage.getItem(SAVED_NEWS_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.map((value) => String(value)).filter(Boolean);
  } catch {
    return [];
  }
}

function loadReadNewsKeys(): string[] {
  try {
    const raw = localStorage.getItem(READ_NEWS_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.map((value) => String(value)).filter(Boolean);
  } catch {
    return [];
  }
}

function loadNewsFontScale(): number {
  try {
    const raw = Number(localStorage.getItem(NEWS_FONT_SCALE_KEY));
    if (!Number.isFinite(raw)) return 100;
    return clampNumber(Math.round(raw), NEWS_FONT_MIN, NEWS_FONT_MAX);
  } catch {
    return 100;
  }
}

function loadNewsColumnWidths(): Record<NewsColumnKey, number> {
  try {
    const raw = localStorage.getItem(NEWS_COLUMN_WIDTHS_KEY);
    if (!raw) return { ...NEWS_COLUMN_DEFAULT_WIDTHS };
    const parsed = JSON.parse(raw) as Partial<Record<NewsColumnKey, number>>;
    return {
      headline: clampNumber(Number(parsed.headline ?? NEWS_COLUMN_DEFAULT_WIDTHS.headline), NEWS_COLUMN_MIN_WIDTHS.headline, 900),
      category: clampNumber(Number(parsed.category ?? NEWS_COLUMN_DEFAULT_WIDTHS.category), NEWS_COLUMN_MIN_WIDTHS.category, 360),
      source: clampNumber(Number(parsed.source ?? NEWS_COLUMN_DEFAULT_WIDTHS.source), NEWS_COLUMN_MIN_WIDTHS.source, 360),
      time: clampNumber(Number(parsed.time ?? NEWS_COLUMN_DEFAULT_WIDTHS.time), NEWS_COLUMN_MIN_WIDTHS.time, 180),
      save: clampNumber(Number(parsed.save ?? NEWS_COLUMN_DEFAULT_WIDTHS.save), NEWS_COLUMN_MIN_WIDTHS.save, 180)
    };
  } catch {
    return { ...NEWS_COLUMN_DEFAULT_WIDTHS };
  }
}

export function NewsModule() {
  const [news, setNews] = useState<NewsItem[]>([]);
  const [savedNewsKeys, setSavedNewsKeys] = useState<string[]>(() => loadSavedNewsKeys());
  const [readNewsKeys, setReadNewsKeys] = useState<string[]>(() => loadReadNewsKeys());
  const [fontScalePct, setFontScalePct] = useState<number>(() => loadNewsFontScale());
  const [columnWidths, setColumnWidths] = useState<Record<NewsColumnKey, number>>(() => loadNewsColumnWidths());
  const [isResizingColumn, setIsResizingColumn] = useState(false);
  const [optionsOpen, setOptionsOpen] = useState(false);
  const [allCategoryFilters, setAllCategoryFilters] = useState<NewsCategory[]>(["markets", "world", "economy", "politics"]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [marketsLiveFallbackStage, setMarketsLiveFallbackStage] = useState(0);
  const marketsLiveIframeRef = useRef<HTMLIFrameElement | null>(null);
  const marketsLiveTimeoutRef = useRef<number | null>(null);
  const optionsMenuRef = useRef<HTMLDivElement | null>(null);
  const columnResizeRef = useRef<{ key: NewsColumnKey; startX: number; startWidth: number } | null>(null);

  const marketsLiveSrc = useMemo(() => {
    if (marketsLiveFallbackStage <= 0) return buildYoutubeEmbedUrl(MARKETS_LIVE_PRIMARY_EMBED_URL);
    if (marketsLiveFallbackStage === 1) return buildYoutubeEmbedUrl(MARKETS_LIVE_SECONDARY_EMBED_URL);
    return "";
  }, [marketsLiveFallbackStage]);

  const newsShellStyle = useMemo<CSSProperties>(
    () =>
      ({
        ["--news-font-scale" as string]: String(fontScalePct / 100)
      }) as CSSProperties,
    [fontScalePct]
  );

  async function refreshNews(silent = false) {
    if (!silent) setLoading(true);
    try {
      const rows = await getNews(180);
      setNews(rows);
      setError("");
    } catch (err) {
      setError(String(err));
    } finally {
      setLoading(false);
    }
  }

  function clearMarketsLiveTimeout() {
    if (marketsLiveTimeoutRef.current !== null) {
      window.clearTimeout(marketsLiveTimeoutRef.current);
      marketsLiveTimeoutRef.current = null;
    }
  }

  function activateNextMarketsLiveFallback() {
    clearMarketsLiveTimeout();
    setMarketsLiveFallbackStage((current) => (current < 2 ? current + 1 : current));
  }

  function armMarketsLiveFallbackWatchdog() {
    clearMarketsLiveTimeout();
    marketsLiveTimeoutRef.current = window.setTimeout(() => {
      activateNextMarketsLiveFallback();
    }, LIVE_FALLBACK_TIMEOUT_MS);
  }

  function attachMarketsLivePlayerListeners() {
    clearMarketsLiveTimeout();
    const target = marketsLiveIframeRef.current?.contentWindow;
    if (!target) return;
    const send = (payload: Record<string, unknown>) => {
      target.postMessage(JSON.stringify(payload), "*");
    };
    send({ event: "listening", id: "markets-live-player" });
    send({ event: "command", func: "addEventListener", args: ["onStateChange"], id: "markets-live-player" });
    send({ event: "command", func: "addEventListener", args: ["onError"], id: "markets-live-player" });
    send({ event: "command", func: "mute", args: [], id: "markets-live-player" });
    send({ event: "command", func: "playVideo", args: [], id: "markets-live-player" });
  }

  function adjustFontScale(delta: number) {
    setFontScalePct((current) => clampNumber(current + delta, NEWS_FONT_MIN, NEWS_FONT_MAX));
  }

  function resetVisualSettings() {
    setFontScalePct(100);
    setColumnWidths({ ...NEWS_COLUMN_DEFAULT_WIDTHS });
  }

  function startColumnResize(key: NewsColumnKey, event: ReactMouseEvent<HTMLButtonElement>) {
    event.preventDefault();
    columnResizeRef.current = {
      key,
      startX: event.clientX,
      startWidth: columnWidths[key]
    };
    setIsResizingColumn(true);
  }

  useEffect(() => {
    void refreshNews();
    const interval = window.setInterval(() => {
      void refreshNews(true);
    }, REFRESH_MS);
    return () => window.clearInterval(interval);
  }, []);

  useEffect(() => {
    if (marketsLiveFallbackStage >= 2) {
      clearMarketsLiveTimeout();
      return;
    }
    armMarketsLiveFallbackWatchdog();
    return () => clearMarketsLiveTimeout();
  }, [marketsLiveFallbackStage]);

  useEffect(() => {
    function handleMarketsLiveMessage(event: MessageEvent) {
      if (!String(event.origin || "").includes("youtube")) return;
      const payload = parseYoutubePlayerMessage(event.data);
      if (!payload) return;
      const evt = String(payload.event || "");
      if (evt === "onError") {
        activateNextMarketsLiveFallback();
        return;
      }
      if (evt !== "onStateChange") return;
      const state = Number(payload.info);
      if ([0, 1, 2, 3, 5].includes(state)) {
        clearMarketsLiveTimeout();
      }
    }

    window.addEventListener("message", handleMarketsLiveMessage);
    return () => window.removeEventListener("message", handleMarketsLiveMessage);
  }, []);

  useEffect(() => {
    function handleColumnResizeMove(event: MouseEvent) {
      const current = columnResizeRef.current;
      if (!current) return;
      const delta = event.clientX - current.startX;
      const maxWidthByCol: Record<NewsColumnKey, number> = {
        headline: 1000,
        category: 420,
        source: 420,
        time: 220,
        save: 220
      };
      const nextWidth = clampNumber(
        current.startWidth + delta,
        NEWS_COLUMN_MIN_WIDTHS[current.key],
        maxWidthByCol[current.key]
      );
      setColumnWidths((prev) => {
        if (prev[current.key] === nextWidth) return prev;
        return { ...prev, [current.key]: nextWidth };
      });
    }

    function stopColumnResize() {
      if (!columnResizeRef.current) return;
      columnResizeRef.current = null;
      setIsResizingColumn(false);
    }

    window.addEventListener("mousemove", handleColumnResizeMove);
    window.addEventListener("mouseup", stopColumnResize);
    return () => {
      window.removeEventListener("mousemove", handleColumnResizeMove);
      window.removeEventListener("mouseup", stopColumnResize);
    };
  }, []);

  useEffect(() => {
    function handleOutsideClick(event: MouseEvent) {
      if (!optionsMenuRef.current) return;
      if (!optionsMenuRef.current.contains(event.target as Node)) {
        setOptionsOpen(false);
      }
    }
    window.addEventListener("mousedown", handleOutsideClick);
    return () => window.removeEventListener("mousedown", handleOutsideClick);
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem(NEWS_FONT_SCALE_KEY, String(fontScalePct));
    } catch {
      // ignore localStorage write errors
    }
  }, [fontScalePct]);

  useEffect(() => {
    try {
      localStorage.setItem(NEWS_COLUMN_WIDTHS_KEY, JSON.stringify(columnWidths));
    } catch {
      // ignore localStorage write errors
    }
  }, [columnWidths]);

  const allCategoryOptions = useMemo(
    () => NEWS_CATEGORY_ORDER.filter((category) => news.some((item) => normalizeCategory(item) === category)),
    [news]
  );

  const allRowsFiltered = useMemo(
    () => news.filter((item) => allCategoryFilters.includes(normalizeCategory(item))),
    [news, allCategoryFilters]
  );

  useEffect(() => {
    if (allCategoryOptions.length === 0) return;
    setAllCategoryFilters((current) => {
      const kept = current.filter((category) => allCategoryOptions.includes(category));
      const missing = allCategoryOptions.filter((category) => !kept.includes(category));
      const next = kept.length === 0 ? [...allCategoryOptions] : [...kept, ...missing];
      if (next.length === current.length && next.every((value, idx) => value === current[idx])) {
        return current;
      }
      return next;
    });
  }, [allCategoryOptions]);

  function toggleSaved(item: NewsItem) {
    const key = newsSaveKey(item);
    setSavedNewsKeys((current) => {
      const next = current.includes(key) ? current.filter((row) => row !== key) : [...current, key];
      localStorage.setItem(SAVED_NEWS_KEY, JSON.stringify(next));
      return next;
    });
  }

  function isSaved(item: NewsItem): boolean {
    return savedNewsKeys.includes(newsSaveKey(item));
  }

  function markAsRead(item: NewsItem) {
    const key = newsSaveKey(item);
    setReadNewsKeys((current) => {
      if (current.includes(key)) return current;
      const next = [...current, key];
      localStorage.setItem(READ_NEWS_KEY, JSON.stringify(next));
      return next;
    });
  }

  function isRead(item: NewsItem): boolean {
    return readNewsKeys.includes(newsSaveKey(item));
  }

  function openNews(item: NewsItem) {
    markAsRead(item);
    window.open(item.url, "_blank", "noopener,noreferrer");
  }

  function toggleAllFilter(category: NewsCategory) {
    setAllCategoryFilters((current) => {
      if (current.includes(category)) {
        if (current.length === 1) return current;
        return current.filter((value) => value !== category);
      }
      return [...current, category];
    });
  }

  function enableAllFilters() {
    setAllCategoryFilters([...allCategoryOptions]);
  }

  function renderSection(title: string, rows: NewsItem[], totalCount?: number, scrollable = false) {
    const total = totalCount ?? rows.length;
    return (
      <section className="news-section">
        <div className="news-section-head">
          <h3>{title}</h3>
          <span className="muted-text">{rows.length === total ? `${rows.length} itens` : `${rows.length}/${total} itens`}</span>
        </div>
        <div className={`table-wrap news-table-wrap${scrollable ? " scrollable" : ""}`}>
          <table className="data-table news-table">
            <colgroup>
              <col className="news-col-headline" style={{ width: columnWidths.headline }} />
              <col className="news-col-category" style={{ width: columnWidths.category }} />
              <col className="news-col-source" style={{ width: columnWidths.source }} />
              <col className="news-col-time" style={{ width: columnWidths.time }} />
              <col className="news-col-save" style={{ width: columnWidths.save }} />
            </colgroup>
            <thead>
              <tr>
                <th>
                  <div className="news-th-content">
                    <span>Headline</span>
                    <button
                      type="button"
                      className="news-col-resizer"
                      onMouseDown={(event) => startColumnResize("headline", event)}
                      aria-label="Redimensionar coluna Headline"
                      title="Arraste para ajustar largura da coluna"
                    />
                  </div>
                </th>
                <th>
                  <div className="news-th-content">
                    <span>Categoria</span>
                    <button
                      type="button"
                      className="news-col-resizer"
                      onMouseDown={(event) => startColumnResize("category", event)}
                      aria-label="Redimensionar coluna Categoria"
                      title="Arraste para ajustar largura da coluna"
                    />
                  </div>
                </th>
                <th>
                  <div className="news-th-content">
                    <span>Source</span>
                    <button
                      type="button"
                      className="news-col-resizer"
                      onMouseDown={(event) => startColumnResize("source", event)}
                      aria-label="Redimensionar coluna Source"
                      title="Arraste para ajustar largura da coluna"
                    />
                  </div>
                </th>
                <th>
                  <div className="news-th-content">
                    <span>Hora</span>
                    <button
                      type="button"
                      className="news-col-resizer"
                      onMouseDown={(event) => startColumnResize("time", event)}
                      aria-label="Redimensionar coluna Hora"
                      title="Arraste para ajustar largura da coluna"
                    />
                  </div>
                </th>
                <th>
                  <div className="news-th-content">
                    <span>Salvar</span>
                    <button
                      type="button"
                      className="news-col-resizer"
                      onMouseDown={(event) => startColumnResize("save", event)}
                      aria-label="Redimensionar coluna Salvar"
                      title="Arraste para ajustar largura da coluna"
                    />
                  </div>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 ? (
                <tr className="quotes-empty-row">
                  <td colSpan={5}>Sem noticias nesta secao.</td>
                </tr>
              ) : (
                rows.map((item) => {
                  const itemId = newsIdentity(item);
                  const read = isRead(item);
                  const saved = isSaved(item);
                  return (
                    <tr key={itemId} className={`news-row ${read ? "read" : "unread"}`}>
                      <td>
                        <button type="button" className="ghost-btn news-select-btn" onClick={() => openNews(item)}>
                          <span className="news-row-headline">{item.headline}</span>
                          {item.summary && <small className="news-row-summary">{compactSummary(item.summary)}</small>}
                        </button>
                      </td>
                      <td>{categoryLabel(normalizeCategory(item))}</td>
                      <td>{item.source}</td>
                      <td>{formatPublishedAtCompact(item.published_at)}</td>
                      <td>
                        <button
                          type="button"
                          className={`news-save-btn${saved ? " active" : ""}`}
                          onClick={() => toggleSaved(item)}
                        >
                          {saved ? "Salva" : "Salvar"}
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </section>
    );
  }

  return (
    <section className={`news-shell${isResizingColumn ? " news-shell-resizing" : ""}`} style={newsShellStyle}>
      <div className="news-live-layout">
        <div className="card news-standalone news-live-main">
          <div className="news-actions">
            <div className="news-actions-left">
              <div className="quotes-tabs">
                <button type="button" className="quotes-tab-btn active">
                  All
                </button>
              </div>
              <div className="news-options-wrap" ref={optionsMenuRef}>
                <button
                  type="button"
                  className={`news-options-toggle${optionsOpen ? " active" : ""}`}
                  onClick={() => setOptionsOpen((current) => !current)}
                  aria-label="Opcoes de visualizacao"
                >
                  ...
                </button>
                {optionsOpen && (
                  <div className="news-options-menu">
                    <div className="news-font-controls">
                      <span className="muted-text">Fonte</span>
                      <button
                        type="button"
                        className="news-view-font-btn"
                        onClick={() => adjustFontScale(-5)}
                        disabled={fontScalePct <= NEWS_FONT_MIN}
                      >
                        A-
                      </button>
                      <span className="news-font-value">{fontScalePct}%</span>
                      <button
                        type="button"
                        className="news-view-font-btn"
                        onClick={() => adjustFontScale(5)}
                        disabled={fontScalePct >= NEWS_FONT_MAX}
                      >
                        A+
                      </button>
                      <button type="button" className="news-view-font-btn" onClick={resetVisualSettings}>
                        Reset
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>
            <span className="muted-text">{savedNewsKeys.length} salvas</span>
          </div>
          {loading && <p>Carregando noticias...</p>}
          {error && <p className="error-text">{error}</p>}
          <div className="news-filter-row">
            <span className="muted-text">Filtro:</span>
            <button
              type="button"
              className={`news-filter-chip${allCategoryFilters.length === allCategoryOptions.length ? " active" : ""}`}
              onClick={enableAllFilters}
            >
              Todos
            </button>
            {allCategoryOptions.map((category) => (
              <button
                key={`news-filter-${category}`}
                type="button"
                className={`news-filter-chip${allCategoryFilters.includes(category) ? " active" : ""}`}
                onClick={() => toggleAllFilter(category)}
              >
                {categoryLabel(category)}
              </button>
            ))}
          </div>
          {renderSection("WSJ All", allRowsFiltered, allRowsFiltered.length, true)}
        </div>

        <aside className="card news-live-card">
          <div className="card-title-row">
            <div className="card-title">Markets Live</div>
            <a className="chart-action-btn" href={MARKETS_LIVE_FALLBACK_URL} target="_blank" rel="noreferrer">
              Abrir
            </a>
          </div>
          <div className="muted-text">YouTube @markets</div>
          {import.meta.env.VITE_ENABLE_EXTERNAL_MEDIA !== "true" ? (
            <div className="news-live-frame" style={{ display: "grid", placeItems: "center", padding: "0.9rem" }}>Vídeo externo desativado</div>
          ) : marketsLiveFallbackStage < 2 ? (
            <iframe
              ref={marketsLiveIframeRef}
              className="news-live-frame"
              src={marketsLiveSrc}
              title="markets-live"
              loading="lazy"
              allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
              referrerPolicy="strict-origin-when-cross-origin"
              onLoad={attachMarketsLivePlayerListeners}
              onError={activateNextMarketsLiveFallback}
              allowFullScreen
            />
          ) : (
            <div className="news-live-frame" style={{ display: "grid", placeItems: "center", padding: "0.9rem" }}>
              <a className="primary-btn" href={MARKETS_LIVE_FALLBACK_URL} target="_blank" rel="noreferrer">
                Abrir transmissao ao vivo
              </a>
            </div>
          )}
        </aside>

        <aside className="card news-market-card">
          <QuotesModule />
        </aside>
      </div>
    </section>
  );
}

