import { useEffect, useMemo, useState } from "react";

import {
  getBondCurves,
  getBondYieldTable,
  getCommodities,
  getMarketMoverSets,
  getMarketMovers,
  getQuotes
} from "../../api/services";
import { PlotlyBondCurveChart, type BondCurveTrace } from "../../components/PlotlyBondCurveChart";
import type {
  BondCurvesResponse,
  BondYieldTableResponse,
  CommoditiesResponse,
  MarketMoverSetOption,
  MarketMoversResponse,
  QuoteRow,
  QuotesResponse
} from "../../types/contracts";
import type { PanelWidgetComponentBaseProps } from "../types";

const REGION_LABELS: Record<string, string> = {
  global: "Global",
  americas: "Americas",
  europeandafrica: "EMEA",
  asiapacific: "APAC"
};

function parseQuoteIdentifier(row: QuoteRow): string | null {
  return row.symbol || row.index || null;
}

function toCurveTraces(payload: BondCurvesResponse | null, regionCode: string): BondCurveTrace[] {
  const region = (payload?.regions ?? []).find((item) => item.region_code === regionCode) ?? (payload?.regions ?? [])[0];
  if (!region || !region.categories?.length) return [];
  return [
    {
      name: `${region.region_code} Latest`,
      x: region.categories,
      y: region.latest ?? [],
      color: "#ff8b1a",
      dash: "solid"
    },
    {
      name: `${region.region_code} 1W`,
      x: region.categories,
      y: region.one_week ?? [],
      color: "#4cc9f0",
      dash: "dot"
    },
    {
      name: `${region.region_code} 1M`,
      x: region.categories,
      y: region.one_month ?? [],
      color: "#90be6d",
      dash: "dash"
    }
  ];
}

export function MarketsWidget({
  state,
  size,
  incomingContext,
  onStatePatch,
  onPublishContext
}: PanelWidgetComponentBaseProps<"markets">) {
  const [quotes, setQuotes] = useState<QuotesResponse | null>(null);
  const [commodities, setCommodities] = useState<CommoditiesResponse | null>(null);
  const [moverSets, setMoverSets] = useState<MarketMoverSetOption[]>([]);
  const [movers, setMovers] = useState<MarketMoversResponse | null>(null);
  const [bondCurves, setBondCurves] = useState<BondCurvesResponse | null>(null);
  const [bondTable, setBondTable] = useState<BondYieldTableResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!incomingContext?.identifier) return;
    const nextId = incomingContext.identifier.toUpperCase();
    if ((state.selected_identifier ?? "").toUpperCase() === nextId) return;
    onStatePatch({ selected_identifier: nextId });
  }, [incomingContext, onStatePatch, state.selected_identifier]);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    setError("");

    async function load() {
      try {
        if (state.tab === "indices") {
          const payload = await getQuotes(state.indices_region);
          if (!mounted) return;
          setQuotes(payload);
        } else if (state.tab === "commodities") {
          const payload = await getCommodities();
          if (!mounted) return;
          setCommodities(payload);
        } else if (state.tab === "movers") {
          const sets = moverSets.length > 0 ? moverSets : await getMarketMoverSets();
          const selectedSet = sets.find((row) => row.value === state.movers_ranking_set)?.value ?? sets[0]?.value ?? state.movers_ranking_set;
          const data = await getMarketMovers(selectedSet);
          if (!mounted) return;
          setMoverSets(sets);
          setMovers(data);
          if (selectedSet !== state.movers_ranking_set) {
            onStatePatch({ movers_ranking_set: selectedSet });
          }
        } else if (state.tab === "bonds") {
          const [curves, table] = await Promise.all([
            getBondCurves([state.bonds_region]),
            getBondYieldTable(state.bonds_region)
          ]);
          if (!mounted) return;
          setBondCurves(curves);
          setBondTable(table);
        }
      } catch (err) {
        if (!mounted) return;
        setError(String(err));
      } finally {
        if (mounted) setLoading(false);
      }
    }

    void load();
    return () => {
      mounted = false;
    };
  }, [moverSets, onStatePatch, state.bonds_region, state.indices_region, state.movers_ranking_set, state.tab]);

  const curveTraces = useMemo(() => toCurveTraces(bondCurves, state.bonds_region), [bondCurves, state.bonds_region]);
  const compact = size.width < 560;

  return (
    <div className="panel-widget-surface panel-markets-widget">
      <div className="panel-inline-toolbar panel-markets-toolbar">
        <div className="tab-row">
          {([
            ["indices", "Indices"],
            ["commodities", "Commodities"],
            ["movers", "Movers"],
            ["bonds", "Bonds"]
          ] as const).map(([tab, label]) => (
            <button
              key={`mkt-tab-${tab}`}
              type="button"
              className={`tab-btn${state.tab === tab ? " active" : ""}`}
              onClick={() => onStatePatch({ tab })}
            >
              {label}
            </button>
          ))}
        </div>

        {state.tab === "indices" ? (
          <select
            className="text-input"
            value={state.indices_region}
            onChange={(event) => onStatePatch({ indices_region: event.target.value as typeof state.indices_region })}
          >
            {Object.entries(REGION_LABELS).map(([value, label]) => (
              <option key={`region-${value}`} value={value}>
                {label}
              </option>
            ))}
          </select>
        ) : null}

        {state.tab === "movers" ? (
          <select
            className="text-input"
            value={state.movers_ranking_set}
            onChange={(event) => onStatePatch({ movers_ranking_set: event.target.value })}
          >
            {moverSets.map((item) => (
              <option key={`mover-set-${item.value}`} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        ) : null}

        {state.tab === "bonds" ? (
          <select
            className="text-input"
            value={state.bonds_region}
            onChange={(event) => onStatePatch({ bonds_region: event.target.value as typeof state.bonds_region })}
          >
            {["US", "UK", "EUR", "JP"].map((value) => (
              <option key={`bonds-region-${value}`} value={value}>
                {value}
              </option>
            ))}
          </select>
        ) : null}
      </div>

      {incomingContext?.identifier ? (
        <div className="panel-widget-context-banner">
          Link ativo: <strong>{incomingContext.identifier}</strong>
        </div>
      ) : null}

      {loading ? <p>Carregando...</p> : null}
      {error ? <p className="error-text">{error}</p> : null}

      {!loading && !error && state.tab === "indices" ? (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Index</th>
                <th>Last</th>
                <th>Change</th>
                <th>52W</th>
              </tr>
            </thead>
            <tbody>
              {(quotes?.rows ?? []).map((row) => {
                const identifier = parseQuoteIdentifier(row);
                const selected = identifier && (state.selected_identifier ?? "").toUpperCase() === identifier.toUpperCase();
                return (
                  <tr key={`${row.region}-${row.index}-${row.symbol ?? ""}`} className={selected ? "panel-row-selected" : ""}>
                    <td>
                      <button
                        type="button"
                        className="panel-link-btn"
                        onClick={() => {
                          const id = identifier;
                          if (!id) return;
                          onStatePatch({ selected_identifier: id });
                          onPublishContext({
                            asset_type: "equities",
                            identifier: id,
                            label: row.index
                          });
                        }}
                      >
                        {row.index}
                      </button>
                    </td>
                    <td>{row.last ?? "-"}</td>
                    <td>{row.change_pct ?? row.change ?? "-"}</td>
                    <td>
                      {row.low_52w ?? "-"} / {row.high_52w ?? "-"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : null}

      {!loading && !error && state.tab === "commodities" ? (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Commodity</th>
                <th>Last</th>
                <th>Change</th>
                <th>52W</th>
              </tr>
            </thead>
            <tbody>
              {(commodities?.sections ?? []).flatMap((section) =>
                (section.rows ?? []).map((row) => (
                  <tr key={`${section.title}-${row.commodity}`}>
                    <td>{row.commodity}</td>
                    <td>{row.last ?? "-"}</td>
                    <td>{row.change_pct ?? row.change ?? "-"}</td>
                    <td>
                      {row.low_52w ?? "-"} / {row.high_52w ?? "-"}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      ) : null}

      {!loading && !error && state.tab === "movers" ? (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Ativo</th>
                <th>Last</th>
                <th>Change</th>
                <th>Volume</th>
              </tr>
            </thead>
            <tbody>
              {(movers?.tables ?? []).flatMap((table) =>
                (table.rows ?? []).map((row) => {
                  const identifier = row.symbol ?? row.name;
                  const selected = (state.selected_identifier ?? "").toUpperCase() === String(identifier).toUpperCase();
                  return (
                    <tr key={`${table.ranking_type}-${row.symbol ?? row.name}`} className={selected ? "panel-row-selected" : ""}>
                      <td>
                        <button
                          type="button"
                          className="panel-link-btn"
                          onClick={() => {
                            onStatePatch({ selected_identifier: identifier });
                            onPublishContext({
                              asset_type: "equities",
                              identifier,
                              label: row.name
                            });
                          }}
                        >
                          {row.symbol || row.name}
                        </button>
                      </td>
                      <td>{row.last ?? "-"}</td>
                      <td>{row.change_pct ?? row.change ?? "-"}</td>
                      <td>{row.volume ?? "-"}</td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      ) : null}

      {!loading && !error && state.tab === "bonds" ? (
        <div className={`panel-bonds-widget-layout${compact ? " compact" : ""}`}>
          <div className="panel-bonds-curve">
            <PlotlyBondCurveChart traces={curveTraces} height={compact ? 220 : 260} title={`${state.bonds_region} Yield Curve`} />
          </div>
          <div className="table-wrap panel-bonds-table">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Maturity</th>
                  <th>Current</th>
                  <th>1W</th>
                  <th>1M</th>
                  <th>Chg</th>
                </tr>
              </thead>
              <tbody>
                {(bondTable?.rows ?? []).map((row) => (
                  <tr key={`bond-row-${row.maturity}`}>
                    <td>{row.maturity}</td>
                    <td>{row.current ?? "-"}</td>
                    <td>{row.one_week_ago ?? "-"}</td>
                    <td>{row.one_month_ago ?? "-"}</td>
                    <td>{row.today_change ?? "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}
    </div>
  );
}
