import { useEffect, useMemo, useState } from "react";

import {
  getFixedIncomeBondDetail,
  getFixedIncomeBondHistory,
  getFixedIncomeBonds
} from "../../api/services";
import { TradingLineChart, type TradingLineSeries } from "../../components/TradingLineChart";
import type {
  FixedIncomeBondDetailResponse,
  FixedIncomeBondHistoryResponse,
  FixedIncomeBondRow
} from "../../types/contracts";
import type { PanelWidgetComponentBaseProps } from "../types";

function normalizeId(value: string | null | undefined): string {
  return String(value ?? "").trim().toUpperCase();
}

function rowIdentifier(row: FixedIncomeBondRow): string {
  return normalizeId(row.cusip ?? row.issue_symbol_identifier ?? "");
}

function rowLabel(row: FixedIncomeBondRow): string {
  return String(row.issue_symbol_identifier || row.cusip || row.security_description || "Bond");
}

function formatNum(value: number | null | undefined, digits = 3): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "-";
  return value.toFixed(digits);
}

function historyToSeries(payload: FixedIncomeBondHistoryResponse | null, mode: "yield" | "price"): TradingLineSeries[] {
  if (!payload?.rows?.length) return [];
  return [
    {
      id: `${payload.identifier}-${mode}`,
      name: mode === "yield" ? "Yield" : "Price",
      color: mode === "yield" ? "#ff8b1a" : "#4cc9f0",
      points: (payload.rows ?? [])
        .map((row) => ({
          ts: `${row.trade_date}T00:00:00Z`,
          value: mode === "yield" ? (row.last_sale_yield ?? null) : (row.last_sale_price ?? null)
        }))
        .sort((a, b) => Date.parse(a.ts) - Date.parse(b.ts))
    }
  ];
}

export function FixedIncomeWidget({
  state,
  size,
  incomingContext,
  onStatePatch,
  onPublishContext
}: PanelWidgetComponentBaseProps<"fixed_income">) {
  const [rows, setRows] = useState<FixedIncomeBondRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [detail, setDetail] = useState<FixedIncomeBondDetailResponse | null>(null);
  const [history, setHistory] = useState<FixedIncomeBondHistoryResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  useEffect(() => {
    if (incomingContext?.asset_type !== "fixed_income" || !incomingContext.identifier) return;
    const nextId = normalizeId(incomingContext.identifier);
    if (!nextId) return;
    if (normalizeId(state.selected_identifier) === nextId) return;
    onStatePatch({
      bond_type: incomingContext.bond_type ?? state.bond_type,
      selected_identifier: nextId,
      q: nextId
    });
  }, [incomingContext, onStatePatch, state.bond_type, state.selected_identifier]);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    setError("");
    getFixedIncomeBonds({
      bond_type: state.bond_type,
      page: 1,
      page_size: 20,
      q: state.q || undefined,
      issuer_name: state.issuer_name || undefined,
      sort: state.sort || undefined,
      sort_order: state.sort_order
    })
      .then((payload) => {
        if (!mounted) return;
        setRows(payload.rows ?? []);
        if (!state.selected_identifier && (payload.rows ?? [])[0]) {
          onStatePatch({ selected_identifier: rowIdentifier((payload.rows ?? [])[0]) });
        }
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
  }, [onStatePatch, state.bond_type, state.issuer_name, state.q, state.sort, state.sort_order, state.selected_identifier]);

  useEffect(() => {
    const id = normalizeId(state.selected_identifier);
    if (!id) {
      setDetail(null);
      setHistory(null);
      return;
    }
    let mounted = true;
    setDetailLoading(true);
    Promise.all([
      getFixedIncomeBondDetail(state.bond_type, id),
      getFixedIncomeBondHistory(state.bond_type, id)
    ])
      .then(([detailPayload, historyPayload]) => {
        if (!mounted) return;
        setDetail(detailPayload);
        setHistory(historyPayload);
        onPublishContext({
          asset_type: "fixed_income",
          identifier: id,
          bond_type: state.bond_type,
          label: rowLabel(detailPayload.bond)
        });
      })
      .catch((err) => {
        if (!mounted) return;
        setError(String(err));
      })
      .finally(() => {
        if (mounted) setDetailLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [onPublishContext, state.bond_type, state.selected_identifier]);

  const chartSeries = useMemo(() => historyToSeries(history, state.chart_mode), [history, state.chart_mode]);
  const chartHeight = Math.max(170, Math.min(340, size.height - 310));
  const selectedId = normalizeId(state.selected_identifier);
  const watchlistSet = useMemo(() => new Set(state.watchlist.map(normalizeId)), [state.watchlist]);

  function toggleWatchlist(identifier: string) {
    const id = normalizeId(identifier);
    if (!id) return;
    const next = new Set(state.watchlist.map(normalizeId));
    if (next.has(id)) next.delete(id);
    else next.add(id);
    onStatePatch({ watchlist: Array.from(next) });
  }

  return (
    <div className="panel-widget-surface panel-fixed-income-widget">
      <div className="panel-inline-toolbar panel-fixed-income-toolbar">
        <select
          className="text-input"
          value={state.bond_type}
          onChange={(event) =>
            onStatePatch({
              bond_type: event.target.value as typeof state.bond_type,
              selected_identifier: null
            })
          }
        >
          <option value="CA">CA</option>
          <option value="TS">TS</option>
          <option value="TBA">TBA</option>
          <option value="MBS">MBS</option>
          <option value="ABS">ABS</option>
          <option value="CMO">CMO</option>
        </select>
        <input
          className="text-input"
          value={state.q}
          onChange={(event) => onStatePatch({ q: event.target.value })}
          placeholder="CUSIP / symbol"
        />
        <input
          className="text-input"
          value={state.issuer_name}
          onChange={(event) => onStatePatch({ issuer_name: event.target.value })}
          placeholder="Issuer"
        />
        <select className="text-input" value={state.chart_mode} onChange={(event) => onStatePatch({ chart_mode: event.target.value as "yield" | "price" })}>
          <option value="yield">Yield</option>
          <option value="price">Price</option>
        </select>
      </div>

      {incomingContext?.asset_type === "fixed_income" ? (
        <div className="panel-widget-context-banner">
          Link ativo: <strong>{incomingContext.identifier}</strong>
        </div>
      ) : null}

      {error ? <p className="error-text">{error}</p> : null}

      <div className="panel-fixed-income-layout">
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>WL</th>
                <th>Bond</th>
                <th>Issuer</th>
                <th>Yield</th>
                <th>Price</th>
                <th>Maturity</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={6}>Carregando bonds...</td>
                </tr>
              ) : (
                rows.map((row) => {
                  const id = rowIdentifier(row);
                  const selected = id === selectedId;
                  return (
                    <tr key={`${row.bond_type}-${id}`} className={selected ? "panel-row-selected" : ""}>
                      <td>
                        <button type="button" className="panel-link-btn" onClick={() => toggleWatchlist(id)}>
                          {watchlistSet.has(id) ? "★" : "☆"}
                        </button>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="panel-link-btn"
                          onClick={() => onStatePatch({ selected_identifier: id })}
                        >
                          {row.issue_symbol_identifier || row.cusip || id}
                        </button>
                      </td>
                      <td>{row.issuer_name || "-"}</td>
                      <td>{formatNum(row.last_sale_yield)}</td>
                      <td>{formatNum(row.last_sale_price)}</td>
                      <td>{row.maturity_date || "-"}</td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        <div className="panel-fixed-income-side">
          <div className="card panel-fixed-income-detail">
            <div className="panel-fixed-income-detail-head">
              <strong>{selectedId || "Selecione um bond"}</strong>
              {detailLoading ? <span className="muted-text">Carregando...</span> : null}
            </div>
            {detail ? (
              <div className="panel-fixed-income-detail-grid">
                <div>
                  <span className="muted-text">Issuer</span>
                  <strong>{detail.bond.issuer_name || "-"}</strong>
                </div>
                <div>
                  <span className="muted-text">Yield</span>
                  <strong>{formatNum(detail.bond.last_sale_yield)}%</strong>
                </div>
                <div>
                  <span className="muted-text">Price</span>
                  <strong>{formatNum(detail.bond.last_sale_price)}</strong>
                </div>
                <div>
                  <span className="muted-text">Maturity</span>
                  <strong>{detail.bond.maturity_date || "-"}</strong>
                </div>
                <div>
                  <span className="muted-text">S&P / Moody's</span>
                  <strong>
                    {detail.bond.standard_and_poors_rating || "-"} / {detail.bond.moodys_rating || "-"}
                  </strong>
                </div>
                <div>
                  <span className="muted-text">Callable</span>
                  <strong>{detail.bond.is_callable === true ? "Yes" : detail.bond.is_callable === false ? "No" : "-"}</strong>
                </div>
              </div>
            ) : (
              <p className="muted-text">Sem detalhe carregado.</p>
            )}
          </div>

          <div className="card panel-fixed-income-chart-card">
            {chartSeries.length > 0 ? (
              <TradingLineChart
                series={chartSeries}
                height={chartHeight}
                chartStyle="line"
                focusToken={`${state.bond_type}-${selectedId}-${state.chart_mode}`}
              />
            ) : (
              <p className="muted-text">Historico indisponivel.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

