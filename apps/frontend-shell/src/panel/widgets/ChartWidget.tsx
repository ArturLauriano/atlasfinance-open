import { useEffect, useMemo, useRef, useState } from "react";

import { getChartSeries, searchChartAssets } from "../../api/services";
import { TradingLineChart, type TradingLineSeries } from "../../components/TradingLineChart";
import type { ChartInstrumentRequest, ChartSearchItem, ChartSeriesResponse } from "../../types/contracts";
import type { PanelWidgetComponentBaseProps } from "../types";

function instrumentKey(value: ChartInstrumentRequest | null | undefined): string {
  if (!value) return "";
  return `${value.asset_type}|${value.identifier.toUpperCase()}|${value.bond_type ?? ""}`;
}

function toInstrument(item: ChartSearchItem): ChartInstrumentRequest {
  return {
    asset_type: item.asset_type,
    identifier: item.identifier,
    bond_type: item.bond_type ?? undefined,
    source_hint: item.source ?? undefined
  };
}

function toSeries(payload: ChartSeriesResponse | null, selectedLabel: string | null): TradingLineSeries[] {
  if (!payload?.series?.length) return [];
  return payload.series.map((row, idx) => ({
    id: `${row.instrument.asset_type}-${row.instrument.identifier}-${idx}`,
    name: idx === 0 ? (selectedLabel || row.instrument.identifier) : row.instrument.identifier,
    color: idx === 0 ? "#ff8b1a" : "#4cc9f0",
    style: idx === 0 ? "solid" : "dotted",
    points: (row.points ?? []).map((point) => ({
      ts: point.ts,
      value: point.value ?? point.close ?? null,
      open: point.open ?? null,
      high: point.high ?? null,
      low: point.low ?? null,
      close: point.close ?? null
    }))
  }));
}

export function ChartWidget({
  widget,
  state,
  size,
  incomingContext,
  onStatePatch,
  onPublishContext
}: PanelWidgetComponentBaseProps<"chart">) {
  const [suggestions, setSuggestions] = useState<ChartSearchItem[]>([]);
  const [suggestOpen, setSuggestOpen] = useState(false);
  const [suggestLoading, setSuggestLoading] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [seriesPayload, setSeriesPayload] = useState<ChartSeriesResponse | null>(null);
  const suggestControllerRef = useRef<AbortController | null>(null);
  const seriesControllerRef = useRef<AbortController | null>(null);

  useEffect(
    () => () => {
      suggestControllerRef.current?.abort();
      seriesControllerRef.current?.abort();
    },
    []
  );

  useEffect(() => {
    const query = state.query.trim();
    if (query.length < 1) {
      setSuggestions([]);
      setSuggestOpen(false);
      setSuggestLoading(false);
      return;
    }
    const controller = new AbortController();
    suggestControllerRef.current?.abort();
    suggestControllerRef.current = controller;
    const timer = window.setTimeout(async () => {
      setSuggestLoading(true);
      try {
        const res = await searchChartAssets(query, "all", 8, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setSuggestions(res.items ?? []);
        setSuggestOpen(true);
      } catch (err) {
        if (controller.signal.aborted) return;
        if (!String(err).includes("AbortError")) {
          setSuggestions([]);
        }
      } finally {
        if (!controller.signal.aborted) setSuggestLoading(false);
      }
    }, 220);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [state.query]);

  useEffect(() => {
    if (!state.selected) {
      setSeriesPayload(null);
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    seriesControllerRef.current?.abort();
    seriesControllerRef.current = controller;
    setLoading(true);
    setError("");
    getChartSeries(
      {
        instruments: [state.selected],
        metric: "price",
        range: state.range,
        interval: state.interval,
        feed: state.feed
      },
      { signal: controller.signal }
    )
      .then((payload) => {
        if (controller.signal.aborted) return;
        setSeriesPayload(payload);
      })
      .catch((err) => {
        if (controller.signal.aborted) return;
        if (String(err).includes("AbortError")) return;
        setError(String(err));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [state.feed, state.interval, state.range, state.selected]);

  useEffect(() => {
    const ctx = incomingContext;
    if (!ctx?.identifier) return;
    const next: ChartInstrumentRequest = {
      asset_type: ctx.asset_type === "fixed_income" ? "fixed_income" : ctx.asset_type,
      identifier: ctx.identifier,
      bond_type: ctx.bond_type,
      source_hint: ctx.source_hint
    };
    if (instrumentKey(state.selected) === instrumentKey(next)) return;
    onStatePatch({
      selected: next,
      selected_label: ctx.label ?? ctx.identifier,
      query: ctx.identifier
    });
  }, [incomingContext, onStatePatch, state.selected]);

  useEffect(() => {
    if (widget.link_group === "off") return;
    if (!state.selected?.identifier) return;
    onPublishContext({
      asset_type: state.selected.asset_type,
      identifier: state.selected.identifier,
      bond_type: state.selected.bond_type ?? undefined,
      source_hint: state.selected.source_hint ?? undefined,
      label: state.selected_label ?? state.selected.identifier
    });
  }, [onPublishContext, state.selected, state.selected_label, widget.link_group]);

  const chartSeries = useMemo(() => toSeries(seriesPayload, state.selected_label), [seriesPayload, state.selected_label]);
  const chartHeight = Math.max(180, Math.min(520, size.height - 105));

  function applySuggestion(item: ChartSearchItem) {
    onStatePatch({
      selected: toInstrument(item),
      selected_label: item.label,
      query: item.identifier
    });
    setSuggestOpen(false);
  }

  return (
    <div className="panel-widget-surface panel-chart-widget">
      <div className="panel-inline-toolbar panel-chart-toolbar">
        <div className="panel-chart-search-wrap">
          <input
            className="text-input"
            value={state.query}
            onChange={(event) => onStatePatch({ query: event.target.value })}
            placeholder="Buscar ativo (ticker, ETF, bond)"
            onFocus={() => setSuggestOpen((suggestions.length > 0 || suggestLoading) && state.query.trim().length > 0)}
          />
          {suggestOpen ? (
            <div className="panel-suggest-popover">
              {suggestLoading ? <div className="panel-suggest-item muted-text">Buscando...</div> : null}
              {!suggestLoading && suggestions.length === 0 ? (
                <div className="panel-suggest-item muted-text">Sem resultados</div>
              ) : null}
              {suggestions.map((item) => (
                <button
                  key={`${item.asset_type}-${item.identifier}-${item.source}`}
                  type="button"
                  className="panel-suggest-item"
                  onClick={() => applySuggestion(item)}
                >
                  <strong>{item.identifier}</strong>
                  <small>{item.label}</small>
                </button>
              ))}
            </div>
          ) : null}
        </div>

      </div>

      <div className="panel-widget-context-banner">
        {state.selected_label || state.selected?.identifier || "Sem ativo"} {loading ? "- carregando..." : ""}
      </div>

      {error ? <p className="error-text">{error}</p> : null}
      {!error && chartSeries.length === 0 && !loading ? <p className="muted-text">Selecione um ativo para carregar o grafico.</p> : null}

      {chartSeries.length > 0 ? (
        <TradingLineChart
          series={chartSeries}
          height={chartHeight}
          chartStyle={state.chart_style}
          focusToken={`${widget.id}-${state.selected?.identifier}-${state.range}-${state.interval}`}
        />
      ) : null}
    </div>
  );
}
