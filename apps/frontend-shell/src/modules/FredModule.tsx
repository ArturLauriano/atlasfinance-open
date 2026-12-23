import { useEffect, useMemo, useRef, useState } from "react";

import { getFredSeries, searchFredSeries } from "../api/services";
import { PlotlyLineChart, type PlotlySeries } from "../components/PlotlyLineChart";
import type {
  FredAggregationMethod,
  FredFrequency,
  FredSearchItem,
  FredSeriesItem,
  FredSeriesRequest,
  FredSeriesResponse,
  FredUnits
} from "../types/contracts";

const SERIES_COLORS = ["#ff8b1a", "#2f7df6", "#17bebb", "#f45d48"];

type RangePreset = "1Y" | "5Y" | "10Y" | "MAX" | "CUSTOM";
type CompareMode = "raw" | "base100" | "return_pct";

function formatLocalDate(value: Date): string {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function isoToday(): string {
  return formatLocalDate(new Date());
}

function isoYearsAgo(years: number): string {
  const next = new Date();
  next.setFullYear(next.getFullYear() - years);
  return formatLocalDate(next);
}

function truncateText(value: string | null | undefined, max = 220): string {
  const text = String(value ?? "").trim();
  if (!text) return "-";
  if (text.length <= max) return text;
  return `${text.slice(0, max).trimEnd()}...`;
}

function transformValues(points: FredSeriesItem["points"], mode: CompareMode): Array<number | null> {
  if (mode === "raw") {
    return points.map((point) => point.value ?? null);
  }
  let base: number | null = null;
  return points.map((point) => {
    const value = point.value ?? null;
    if (base === null && value !== null && Number.isFinite(value) && value !== 0) {
      base = value;
    }
    if (base === null || value === null || !Number.isFinite(value)) {
      return null;
    }
    if (mode === "base100") {
      return (value / base) * 100;
    }
    return ((value - base) / base) * 100;
  });
}

function buildWindow(
  preset: RangePreset,
  customStart: string,
  customEnd: string
): { observation_start?: string; observation_end?: string; error: string } {
  if (preset === "MAX") {
    return { error: "" };
  }
  if (preset === "CUSTOM") {
    if (!customStart || !customEnd) {
      return { error: "Preencha start e end para a faixa customizada." };
    }
    if (customStart > customEnd) {
      return { error: "A data inicial deve ser menor ou igual a data final." };
    }
    return {
      observation_start: customStart,
      observation_end: customEnd,
      error: ""
    };
  }
  const years = preset === "1Y" ? 1 : preset === "5Y" ? 5 : 10;
  return {
    observation_start: isoYearsAgo(years),
    observation_end: isoToday(),
    error: ""
  };
}

function yAxisTitle(mode: CompareMode, rows: FredSeriesItem[]): string {
  if (mode === "base100") return "Base 100";
  if (mode === "return_pct") return "% desde o inicio";
  const units = Array.from(
    new Set(
      rows
        .filter((row) => row.status === "ok")
        .map((row) => String(row.units ?? "").trim())
        .filter(Boolean)
    )
  );
  if (units.length === 1) return units[0];
  return "Valor";
}

export function FredModule() {
  const [query, setQuery] = useState("");
  const [suggestions, setSuggestions] = useState<FredSearchItem[]>([]);
  const [suggestLoading, setSuggestLoading] = useState(false);
  const [suggestOpen, setSuggestOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [selected, setSelected] = useState<FredSearchItem[]>([]);

  const [units, setUnits] = useState<FredUnits>("lin");
  const [frequency, setFrequency] = useState<FredFrequency>("native");
  const [aggregationMethod, setAggregationMethod] = useState<FredAggregationMethod>("avg");
  const [rangePreset, setRangePreset] = useState<RangePreset>("5Y");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");
  const [compareMode, setCompareMode] = useState<CompareMode>("raw");

  const [payload, setPayload] = useState<FredSeriesResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [requestError, setRequestError] = useState("");

  const wrapRef = useRef<HTMLDivElement | null>(null);
  const searchControllerRef = useRef<AbortController | null>(null);
  const seriesControllerRef = useRef<AbortController | null>(null);

  const windowConfig = useMemo(() => buildWindow(rangePreset, customStart, customEnd), [rangePreset, customStart, customEnd]);
  const rangeError = windowConfig.error;

  useEffect(
    () => () => {
      searchControllerRef.current?.abort();
      seriesControllerRef.current?.abort();
    },
    []
  );

  useEffect(() => {
    function onMouseDown(event: MouseEvent) {
      if (!wrapRef.current) return;
      if (!wrapRef.current.contains(event.target as Node)) {
        setSuggestOpen(false);
        setActiveIndex(-1);
      }
    }
    window.addEventListener("mousedown", onMouseDown);
    return () => window.removeEventListener("mousedown", onMouseDown);
  }, []);

  useEffect(() => {
    if (rangePreset !== "CUSTOM") return;
    if (customStart && customEnd) return;
    setCustomStart(isoYearsAgo(5));
    setCustomEnd(isoToday());
  }, [rangePreset, customStart, customEnd]);

  useEffect(() => {
    const trimmed = query.trim();
    if (trimmed.length < 2) {
      setSuggestions([]);
      setSuggestLoading(false);
      setSuggestOpen(false);
      return;
    }
    const controller = new AbortController();
    searchControllerRef.current?.abort();
    searchControllerRef.current = controller;
    const timer = window.setTimeout(async () => {
      try {
        setSuggestLoading(true);
        const response = await searchFredSeries(trimmed, 12, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setSuggestions(response.items ?? []);
        setSuggestOpen(true);
      } catch (err) {
        if (controller.signal.aborted || String(err).includes("AbortError")) return;
        setSuggestions([]);
      } finally {
        if (!controller.signal.aborted) {
          setSuggestLoading(false);
        }
      }
    }, 250);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [query]);

  useEffect(() => {
    if (selected.length === 0) {
      seriesControllerRef.current?.abort();
      setPayload(null);
      setLoading(false);
      setRequestError("");
      return;
    }
    if (rangeError) {
      setPayload(null);
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    seriesControllerRef.current?.abort();
    seriesControllerRef.current = controller;
    setLoading(true);
    setRequestError("");

    const requestPayload: FredSeriesRequest = {
      series_ids: selected.map((item) => item.series_id),
      units,
      frequency,
      aggregation_method: aggregationMethod,
      ...(windowConfig.observation_start ? { observation_start: windowConfig.observation_start } : {}),
      ...(windowConfig.observation_end ? { observation_end: windowConfig.observation_end } : {})
    };

    getFredSeries(requestPayload, { signal: controller.signal })
      .then((response) => {
        if (controller.signal.aborted) return;
        setPayload(response);
      })
      .catch((err) => {
        if (controller.signal.aborted || String(err).includes("AbortError")) return;
        setPayload(null);
        setRequestError(String(err));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [aggregationMethod, frequency, rangeError, selected, units, windowConfig]);

  useEffect(() => {
    if (selected.length > 1 && compareMode === "raw") {
      setCompareMode("base100");
    }
    if (selected.length <= 1 && compareMode !== "raw") {
      setCompareMode("raw");
    }
  }, [compareMode, selected.length]);

  const rows = payload?.series ?? [];
  const okRows = rows.filter((row) => row.status === "ok" && (row.points?.length ?? 0) > 0);
  const rawAllowed =
    okRows.length <= 1 || new Set(okRows.map((row) => String(row.units ?? "").trim()).filter(Boolean)).size <= 1;

  useEffect(() => {
    if (!rawAllowed && compareMode === "raw") {
      setCompareMode("base100");
    }
  }, [compareMode, rawAllowed]);

  const chartSeries = useMemo<PlotlySeries[]>(
    () =>
      okRows.map((row, idx) => ({
        name: row.title || row.series_id,
        x: (row.points ?? []).map((point) => point.ts),
        y: transformValues(row.points ?? [], compareMode),
        color: SERIES_COLORS[idx % SERIES_COLORS.length],
        width: idx === 0 ? 3 : 2
      })),
    [compareMode, okRows]
  );

  const loadedById = useMemo(() => {
    const map = new Map<string, FredSeriesItem>();
    for (const row of rows) {
      map.set(row.series_id, row);
    }
    return map;
  }, [rows]);

  const displayError = rangeError || requestError;

  function applySuggestion(item: FredSearchItem) {
    setSelected((current) => {
      if (current.some((row) => row.series_id === item.series_id)) {
        return current;
      }
      if (current.length >= 4) {
        return current;
      }
      return [...current, item];
    });
    setQuery("");
    setSuggestOpen(false);
    setActiveIndex(-1);
  }

  function removeSeries(seriesId: string) {
    setSelected((current) => current.filter((item) => item.series_id !== seriesId));
  }

  return (
    <section className="fred-shell">
      <div className="card fred-hero">
        <div className="fred-hero-copy">
          <h2>FRED</h2>
          <p className="muted-text">This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.</p>
          <p className="muted-text">Ao usar esta integração, você concorda com os <a href="https://fred.stlouisfed.org/legal/terms/" target="_blank" rel="noreferrer">termos da API FRED</a>. Use somente sua própria chave e permissões.</p>
          <p className="muted-text">
            Macro, inflacao, atividade e juros com busca dinamica, transformacoes da FRED e comparacao de ate 4 series.
          </p>
        </div>
        <div className="fred-hero-meta">
          <div>Selecionadas: {selected.length}/4</div>
          <div>Fonte: St. Louis Fed</div>
        </div>
      </div>

      <div className="card fred-controls">
        <div className="fred-search-wrap" ref={wrapRef}>
          <input
            className="text-input fred-search-input"
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setSuggestOpen(true);
            }}
            onFocus={() => setSuggestOpen(true)}
            onKeyDown={(event) => {
              if (event.key === "ArrowDown") {
                if (suggestions.length === 0) return;
                event.preventDefault();
                setSuggestOpen(true);
                setActiveIndex((prev) => (prev + 1 >= suggestions.length ? 0 : prev + 1));
                return;
              }
              if (event.key === "ArrowUp") {
                if (suggestions.length === 0) return;
                event.preventDefault();
                setSuggestOpen(true);
                setActiveIndex((prev) => (prev <= 0 ? suggestions.length - 1 : prev - 1));
                return;
              }
              if (event.key === "Escape") {
                setSuggestOpen(false);
                setActiveIndex(-1);
                return;
              }
              if (event.key === "Enter") {
                if (suggestions.length === 0) return;
                event.preventDefault();
                const nextIndex = activeIndex >= 0 && activeIndex < suggestions.length ? activeIndex : 0;
                applySuggestion(suggestions[nextIndex]);
              }
            }}
            placeholder="Buscar serie macro (ex.: GDP, CPI, unemployment, FEDFUNDS)"
          />
          {suggestOpen && (
            <div className="fred-search-menu">
              {suggestLoading && <div className="fred-search-item muted-text">Buscando series...</div>}
              {!suggestLoading && query.trim().length >= 2 && suggestions.length === 0 && (
                <div className="fred-search-item muted-text">Sem resultados.</div>
              )}
              {!suggestLoading &&
                suggestions.map((item, idx) => (
                  <button
                    key={item.series_id}
                    type="button"
                    className={`fred-search-item${activeIndex === idx ? " active" : ""}`}
                    onMouseDown={(event) => event.preventDefault()}
                    onMouseEnter={() => setActiveIndex(idx)}
                    onClick={() => applySuggestion(item)}
                  >
                    <span>{item.label}</span>
                    <small>
                      {item.seasonal_adjustment ?? "-"} | {item.observation_start ?? "-"} ate {item.observation_end ?? "-"}
                    </small>
                  </button>
                ))}
            </div>
          )}
        </div>

        <div className="chip-row">
          {selected.map((item) => (
            <button
              key={item.series_id}
              type="button"
              className="asset-chip active"
              onClick={() => removeSeries(item.series_id)}
              title={item.title}
            >
              {item.series_id} x
            </button>
          ))}
        </div>

        <div className="fred-control-grid">
          <label className="form-label">
            <span>Transformacao</span>
            <select className="text-input" value={units} onChange={(event) => setUnits(event.target.value as FredUnits)}>
              <option value="lin">lin</option>
              <option value="chg">chg</option>
              <option value="ch1">ch1</option>
              <option value="pch">pch</option>
              <option value="pc1">pc1</option>
              <option value="pca">pca</option>
              <option value="cch">cch</option>
              <option value="cca">cca</option>
              <option value="log">log</option>
            </select>
          </label>

          <label className="form-label">
            <span>Frequencia</span>
            <select className="text-input" value={frequency} onChange={(event) => setFrequency(event.target.value as FredFrequency)}>
              <option value="native">native</option>
              <option value="d">daily</option>
              <option value="w">weekly</option>
              <option value="m">monthly</option>
              <option value="q">quarterly</option>
              <option value="sa">semiannual</option>
              <option value="a">annual</option>
            </select>
          </label>

          {frequency !== "native" && (
            <label className="form-label">
              <span>Agregacao</span>
              <select
                className="text-input"
                value={aggregationMethod}
                onChange={(event) => setAggregationMethod(event.target.value as FredAggregationMethod)}
              >
                <option value="avg">avg</option>
                <option value="sum">sum</option>
                <option value="eop">eop</option>
              </select>
            </label>
          )}
        </div>

        <div className="graph-search-mode">
          {(["1Y", "5Y", "10Y", "MAX", "CUSTOM"] as RangePreset[]).map((preset) => (
            <button
              key={preset}
              type="button"
              className={`bonds-chip${rangePreset === preset ? " active" : ""}`}
              onClick={() => setRangePreset(preset)}
            >
              {preset === "CUSTOM" ? "Custom" : preset}
            </button>
          ))}
        </div>

        {rangePreset === "CUSTOM" && (
          <div className="fred-custom-range-grid">
            <label className="form-label">
              <span>Start</span>
              <input className="text-input" type="date" value={customStart} onChange={(event) => setCustomStart(event.target.value)} />
            </label>
            <label className="form-label">
              <span>End</span>
              <input className="text-input" type="date" value={customEnd} onChange={(event) => setCustomEnd(event.target.value)} />
            </label>
          </div>
        )}

        <div className="graph-search-mode">
          <button
            type="button"
            className={`bonds-chip${compareMode === "raw" ? " active" : ""}`}
            onClick={() => setCompareMode("raw")}
            disabled={!rawAllowed}
          >
            Raw
          </button>
          <button
            type="button"
            className={`bonds-chip${compareMode === "base100" ? " active" : ""}`}
            onClick={() => setCompareMode("base100")}
          >
            Base 100
          </button>
          <button
            type="button"
            className={`bonds-chip${compareMode === "return_pct" ? " active" : ""}`}
            onClick={() => setCompareMode("return_pct")}
          >
            % desde o inicio
          </button>
        </div>

        {!rawAllowed && selected.length > 1 && <p className="muted-text">`Raw` fica bloqueado quando as series carregadas usam unidades diferentes.</p>}
      </div>

      {displayError && <p className="error-text">{displayError}</p>}

      <div className="card fred-chart-card">
        {loading && <p>Carregando series FRED...</p>}
        {!loading && selected.length === 0 && <p className="muted-text">Busque uma serie para iniciar o modulo FRED.</p>}
        {!loading && selected.length > 0 && chartSeries.length === 0 && !displayError && (
          <p className="muted-text">Sem dados para os filtros selecionados.</p>
        )}
        {chartSeries.length > 0 && (
          <PlotlyLineChart
            title="Series FRED"
            series={chartSeries}
            yaxisTitle={yAxisTitle(compareMode, okRows)}
            height={480}
            connectGaps={false}
          />
        )}
      </div>

      <div className="fred-meta-grid">
        {selected.map((item) => {
          const row = loadedById.get(item.series_id);
          const title = row?.title ?? item.title ?? item.series_id;
          return (
            <article key={item.series_id} className={`card fred-meta-card${row?.status === "error" ? " warn" : ""}`}>
              <div className="fred-meta-head">
                <div>
                  <strong>{item.series_id}</strong>
                  <div className="muted-text">{title}</div>
                </div>
                <button type="button" className="chart-action-btn" onClick={() => removeSeries(item.series_id)}>
                  Remover
                </button>
              </div>
              <div className="fred-meta-fields">
                <div>
                  <b>Frequencia</b>
                  <span>{row?.frequency ?? item.frequency ?? "-"}</span>
                </div>
                <div>
                  <b>Unidades</b>
                  <span>{row?.units ?? item.units ?? "-"}</span>
                </div>
                <div>
                  <b>Seasonal</b>
                  <span>{row?.seasonal_adjustment ?? item.seasonal_adjustment ?? "-"}</span>
                </div>
                <div>
                  <b>Janela disponivel</b>
                  <span>
                    {String(row?.observation_start ?? item.observation_start ?? "-")} ate{" "}
                    {String(row?.observation_end ?? item.observation_end ?? "-")}
                  </span>
                </div>
                <div>
                  <b>Last updated</b>
                  <span>{row?.last_updated ? new Date(row.last_updated).toLocaleString() : "-"}</span>
                </div>
                <div>
                  <b>Status</b>
                  <span>{row?.status ?? "pending"}</span>
                </div>
              </div>
              {row?.message && <p className="error-text">{row.message}</p>}
              <p className="muted-text fred-notes">{truncateText(row?.notes)}</p>
            </article>
          );
        })}
      </div>
    </section>
  );
}
