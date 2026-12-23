import { useEffect, useMemo, useState } from "react";

import { getNews, getNewsLead } from "../../api/services";
import type { NewsItem, NewsLeadPreview } from "../../types/contracts";
import type { PanelWidgetComponentBaseProps } from "../types";

const PAGE_SIZE = 12;

function normalize(value: unknown): string {
  return String(value ?? "")
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
}

function matchesNews(item: NewsItem, query: string): boolean {
  const q = normalize(query);
  if (!q) return true;
  return [item.headline, item.summary, item.source, ...(item.tags ?? []), item.category]
    .map(normalize)
    .some((text) => text.includes(q));
}

export function NewsListWidget({
  state,
  incomingContext,
  onStatePatch
}: PanelWidgetComponentBaseProps<"news_list">) {
  const [rows, setRows] = useState<NewsItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [lead, setLead] = useState<NewsLeadPreview | null>(null);
  const [leadLoading, setLeadLoading] = useState(false);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    setError("");
    getNews(80)
      .then((items) => {
        if (!mounted) return;
        setRows(items ?? []);
      })
      .catch((err) => {
        if (!mounted) return;
        setError(String(err));
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    const url = state.selected_url;
    if (!url) {
      setLead(null);
      setLeadLoading(false);
      return;
    }
    let mounted = true;
    setLeadLoading(true);
    getNewsLead(url)
      .then((payload) => {
        if (!mounted) return;
        setLead(payload);
      })
      .catch(() => {
        if (!mounted) return;
        setLead(null);
      })
      .finally(() => {
        if (mounted) setLeadLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [state.selected_url]);

  const contextFilter = useMemo(() => {
    if (!incomingContext?.identifier) return "";
    return incomingContext.identifier.trim();
  }, [incomingContext?.identifier]);

  const filteredRows = useMemo(() => {
    let out = rows.filter((item) => matchesNews(item, state.search));
    if (contextFilter) {
      const needle = normalize(contextFilter);
      out = out.filter((item) =>
        [item.headline, item.summary, ...(item.tags ?? [])]
          .map(normalize)
          .some((text) => text.includes(needle))
      );
    }
    if (state.category_filters.length > 0) {
      const selected = new Set(state.category_filters.map((value) => normalize(value)));
      out = out.filter((item) => selected.has(normalize(item.category || "other")));
    }
    out.sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at));
    return out;
  }, [rows, state.search, state.category_filters, contextFilter]);

  const visibleRows = useMemo(() => {
    const source = state.tab === "highlights" ? filteredRows.slice(0, 24) : filteredRows;
    const page = Math.max(1, state.page || 1);
    const start = (page - 1) * PAGE_SIZE;
    return source.slice(start, start + PAGE_SIZE);
  }, [filteredRows, state.tab, state.page]);

  const maxPage = useMemo(() => {
    const sourceSize = state.tab === "highlights" ? Math.min(24, filteredRows.length) : filteredRows.length;
    return Math.max(1, Math.ceil(sourceSize / PAGE_SIZE));
  }, [filteredRows.length, state.tab]);

  useEffect(() => {
    if (state.page <= maxPage) return;
    onStatePatch({ page: maxPage });
  }, [maxPage, onStatePatch, state.page]);

  return (
    <div className="panel-widget-surface panel-news-widget">
      <div className="panel-inline-toolbar panel-news-toolbar">
        <div className="tab-row">
          {(["highlights", "all"] as const).map((tab) => (
            <button
              key={`news-widget-tab-${tab}`}
              type="button"
              className={`tab-btn${state.tab === tab ? " active" : ""}`}
              onClick={() => onStatePatch({ tab, page: 1 })}
            >
              {tab === "highlights" ? "Highlights" : "All"}
            </button>
          ))}
        </div>
        <input
          className="text-input panel-news-search"
          value={state.search}
          onChange={(event) => onStatePatch({ search: event.target.value, page: 1 })}
          placeholder="Filtrar headlines..."
        />
      </div>

      {contextFilter ? (
        <div className="panel-widget-context-banner">
          Link ativo: filtrando por <strong>{contextFilter}</strong>
        </div>
      ) : null}

      {error ? <p className="error-text">{error}</p> : null}
      {loading ? <p>Carregando noticias...</p> : null}

      {!loading && visibleRows.length === 0 ? <p className="muted-text">Nenhuma noticia encontrada.</p> : null}

      {visibleRows.length > 0 ? (
        <div className="panel-news-list">
          {visibleRows.map((item) => {
            const selected = state.selected_url === item.url;
            return (
              <button
                key={item.guid ?? item.url}
                type="button"
                className={`panel-news-row${selected ? " selected" : ""}`}
                onClick={() => onStatePatch({ selected_url: item.url })}
              >
                <div className="panel-news-row-head">
                  <strong>{item.headline}</strong>
                  <span className="muted-text">{new Date(item.published_at).toLocaleString()}</span>
                </div>
                <div className="panel-news-row-meta">
                  <span>{item.source}</span>
                  {item.category ? <span>{item.category}</span> : null}
                </div>
                {item.summary ? <p>{item.summary}</p> : null}
              </button>
            );
          })}
        </div>
      ) : null}

      <div className="panel-widget-footer-row">
        <div className="news-pagination">
          <button
            type="button"
            className="news-font-btn"
            onClick={() => onStatePatch({ page: Math.max(1, state.page - 1) })}
            disabled={state.page <= 1}
          >
            ◀
          </button>
          <span>
            Pag {Math.min(state.page, maxPage)} / {maxPage}
          </span>
          <button
            type="button"
            className="news-font-btn"
            onClick={() => onStatePatch({ page: Math.min(maxPage, state.page + 1) })}
            disabled={state.page >= maxPage}
          >
            ▶
          </button>
        </div>
        {state.selected_url ? (
          <a href={state.selected_url} target="_blank" rel="noreferrer" className="chart-action-btn">
            Abrir fonte
          </a>
        ) : null}
      </div>

      {state.selected_url ? (
        <div className="panel-news-lead card">
          <div className="panel-news-lead-head">
            <strong>Lead preview</strong>
            {leadLoading ? <span className="muted-text">Carregando...</span> : null}
          </div>
          <p className="news-lead-text">{lead?.lead_paragraph || "Preview nao disponivel."}</p>
        </div>
      ) : null}
    </div>
  );
}

