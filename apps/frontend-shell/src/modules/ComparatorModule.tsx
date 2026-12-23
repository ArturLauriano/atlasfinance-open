import { useEffect, useMemo, useState } from "react";

import { listPortfolios, runComparatorFt } from "../api/services";
import { AssetLookup } from "../components/AssetLookup";
import { PlotlyLineChart, type PlotlySeries } from "../components/PlotlyLineChart";
import type { AssetSuggestion, ComparatorFtRunResponse, PortfolioSummary } from "../types/contracts";
import { repairMojibakeText } from "../utils/textEncoding";

interface CompareAssetRow {
  identifier: string;
  name: string;
}

const CHART_COLORS = [
  "#ff8b1a",
  "#4cc9f0",
  "#2ec4b6",
  "#f45d48",
  "#ffd166",
  "#90be6d",
  "#f72585",
  "#4895ef"
];

const PORTFOLIO_PREFIX = "PORT::";

function uniqueLabels(labels: string[]): string[] {
  const seen: Record<string, number> = {};
  return labels.map((label) => {
    if (!seen[label]) {
      seen[label] = 1;
      return label;
    }
    seen[label] += 1;
    return `${label} (${seen[label]})`;
  });
}

function buildSeries(
  data: Array<Record<string, number | string>>,
  keys: string[],
  colors: string[],
  labelMap?: Record<string, string>
): PlotlySeries[] {
  const x = data.map((row) => row.date as string);
  return keys.map((key, idx) => ({
    name: labelMap?.[key] ?? key,
    x,
    y: data.map((row) => (row[key] as number | undefined) ?? null),
    color: colors[idx % colors.length]
  }));
}

function getDefaultStartDate(): string {
  const now = new Date();
  const d = new Date(now.getFullYear() - 5, now.getMonth(), now.getDate());
  const y = d.getFullYear();
  const m = `${d.getMonth() + 1}`.padStart(2, "0");
  const day = `${d.getDate()}`.padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function fmtPct(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "-";
  return `${(value * 100).toFixed(2)}%`;
}

function fmtNum(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "-";
  return value.toFixed(2);
}

function isPortfolioId(identifier: string): boolean {
  return identifier.toUpperCase().startsWith(PORTFOLIO_PREFIX);
}

export function ComparatorModule() {
  const [assets, setAssets] = useState<CompareAssetRow[]>([]);
  const [startDate, setStartDate] = useState(getDefaultStartDate());
  const [data, setData] = useState<ComparatorFtRunResponse | null>(null);
  const [savedPortfolios, setSavedPortfolios] = useState<PortfolioSummary[]>([]);
  const [portfolioLoading, setPortfolioLoading] = useState(false);
  const [portfolioError, setPortfolioError] = useState("");
  const [fullscreenChart, setFullscreenChart] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const identifiers = useMemo(() => assets.map((row) => row.identifier), [assets]);

  const base100ChartData = useMemo(() => {
    if (!data) return [];
    return data.base100.map((point) => ({ date: point.date.slice(0, 10), ...point.values }));
  }, [data]);

  const base100Keys = useMemo(() => {
    if (base100ChartData.length === 0) return [] as string[];
    return Object.keys(base100ChartData[0]).filter((key) => key !== "date");
  }, [base100ChartData]);

  const labelMap = useMemo(() => {
    if (!data) return {} as Record<string, string>;
    const ids = data.metrics.map((row) => row.identifier ?? row.asset);
    const names = data.metrics.map((row) => repairMojibakeText(row.asset || row.identifier || ""));
    const unique = uniqueLabels(names);
    const map: Record<string, string> = {};
    ids.forEach((id, idx) => {
      if (!id) return;
      map[id] = unique[idx] || id;
    });
    return map;
  }, [data]);

  const base100Series = useMemo(
    () => buildSeries(base100ChartData, base100Keys, CHART_COLORS, labelMap),
    [base100ChartData, base100Keys, labelMap]
  );

  useEffect(() => {
    void loadPortfolios();
  }, []);

  async function loadPortfolios() {
    try {
      setPortfolioLoading(true);
      setPortfolioError("");
      const rows = await listPortfolios();
      setSavedPortfolios(rows);
    } catch (err) {
      setPortfolioError("Falha ao carregar carteiras salvas.");
    } finally {
      setPortfolioLoading(false);
    }
  }

  function addAsset(item: AssetSuggestion) {
    setAssets((prev) => {
      const id = item.identifier.toUpperCase();
      if (prev.some((row) => row.identifier === id)) {
        return prev;
      }
      return [...prev, { identifier: id, name: repairMojibakeText(item.name) }];
    });
  }

  function addPortfolio(name: string) {
    const trimmed = name.trim();
    if (!trimmed) return;
    const identifier = `${PORTFOLIO_PREFIX}${trimmed}`;
    setAssets((prev) => {
      if (prev.some((row) => row.identifier === identifier)) {
        return prev;
      }
      return [...prev, { identifier, name: `Carteira: ${trimmed}` }];
    });
  }

  function removeAsset(identifier: string) {
    setAssets((prev) => prev.filter((row) => row.identifier !== identifier));
  }

  async function runComparison() {
    try {
      setLoading(true);
      setError("");
      if (identifiers.length < 2) {
        throw new Error("Selecione pelo menos 2 ativos pelas sugestões.");
      }

      const response = await runComparatorFt({
        identifiers,
        start_date: startDate,
        max_cache_age_days: 1,
        include_ft_risk: true
      });
      setData(response);
    } catch (err) {
      setError(String(err));
    } finally {
      setLoading(false);
    }
  }

  function renderFullscreenChart() {
    if (!fullscreenChart) return null;
    const close = () => setFullscreenChart(null);
    let title = "";
    let content: JSX.Element | null = null;

    if (fullscreenChart === "base100") {
      title = "Comparacao de desempenho (base 100)";
      content = <PlotlyLineChart series={base100Series} yaxisTitle="Base 100" height={620} />;
    }

    if (!content) return null;

    return (
      <div className="chart-fullscreen-overlay" onClick={close}>
        <div className="chart-fullscreen-card" onClick={(e) => e.stopPropagation()}>
          <div className="chart-fullscreen-head">
            <div className="chart-fullscreen-title">{title}</div>
            <button className="primary-btn" type="button" onClick={close}>
              Fechar
            </button>
          </div>
          {content}
        </div>
      </div>
    );
  }

  const selectedIds = useMemo(() => new Set(identifiers), [identifiers]);

  return (
    <section>
      <h2>Comparador de Ativos</h2>
      <p className="muted-text">Busque e clique nas sugestões para montar a lista de comparação.</p>

      <div className="card form-card">
        <label className="form-label">
          <span>Adicionar ativo</span>
          <AssetLookup kind="all" onSelect={addAsset} placeholder="Buscar ativo para comparar" />
        </label>

        <div className="form-label">
          <span>Carteiras salvas</span>
          <div className="chip-row">
            {savedPortfolios.length === 0 && <span className="muted-text">Nenhuma carteira salva.</span>}
            {savedPortfolios.map((row) => {
              const identifier = `${PORTFOLIO_PREFIX}${row.name}`;
              const disabled = selectedIds.has(identifier);
              return (
                <button
                  key={`port-${row.name}`}
                  className="asset-chip"
                  onClick={() => addPortfolio(row.name)}
                  disabled={disabled}
                >
                  {row.name} ({row.asset_count})
                </button>
              );
            })}
            <button className="asset-chip" onClick={loadPortfolios} disabled={portfolioLoading}>
              {portfolioLoading ? "Carregando..." : "Recarregar"}
            </button>
          </div>
          {portfolioError && <span className="error-text">{portfolioError}</span>}
        </div>

        <div className="chip-row">
          {assets.length === 0 && <span className="muted-text">Nenhum ativo selecionado.</span>}
          {assets.map((row) => {
            const name = repairMojibakeText(row.name);
            const label = isPortfolioId(row.identifier) ? name : `${name} (${row.identifier})`;
            return (
              <button key={row.identifier} className="asset-chip" onClick={() => removeAsset(row.identifier)}>
                {label} &times;
              </button>
            );
          })}
        </div>

        <div className="form-grid">
          <label className="form-label">
            <span>Data inicial</span>
            <input className="text-input" type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
          </label>
        </div>
      </div>

      <button className="primary-btn" onClick={runComparison} disabled={loading}>
        {loading ? "Processando..." : "Comparar ativos"}
      </button>
      {error && <p className="error-text">{error}</p>}

      {data && (
        <div className="result-wrap">
          <div className="card chart-card">
            <div className="card-title-row">
              <div className="card-title">Comparacao de desempenho (base 100)</div>
              <button className="chart-action-btn" type="button" onClick={() => setFullscreenChart("base100")}>
                Tela cheia
              </button>
            </div>
            <PlotlyLineChart series={base100Series} yaxisTitle="Base 100" height={320} />
          </div>

          <div className="card">
            <div className="card-title">Métricas históricas</div>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Ativo</th>
                    <th>Identificador</th>
                    <th>Total Return</th>
                    <th>CAGR</th>
                    <th>Vol. Anual</th>
                    <th>Sharpe</th>
                    <th>Drawdown</th>
                    <th>Links FT</th>
                  </tr>
                </thead>
                <tbody>
                  {data.metrics.map((row) => {
                    const identifier = row.identifier ?? "";
                    const identifierLabel = identifier && !isPortfolioId(identifier) ? identifier : "-";
                    return (
                      <tr key={`cmp-${row.identifier ?? row.asset}`}>
                        <td>{repairMojibakeText(row.asset)}</td>
                        <td>{identifierLabel}</td>
                        <td>{fmtPct(row.total_return)}</td>
                        <td>{fmtPct(row.cagr)}</td>
                        <td>{fmtPct(row.vol_annual)}</td>
                        <td>{fmtNum(row.sharpe)}</td>
                        <td>{fmtPct(row.drawdown_min)}</td>
                        <td>
                          {row.summary_url && (
                            <a href={row.summary_url} target="_blank" rel="noreferrer">
                              Summary
                            </a>
                          )}
                          {" "}
                          {row.risk_url && (
                            <a href={row.risk_url} target="_blank" rel="noreferrer">
                              Risk
                            </a>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {data.risk.length > 0 && (
            <div className="card">
              <div className="card-title">Risco FT (1Y/3Y/5Y)</div>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Ativo</th>
                      <th>Benchmark</th>
                      <th>Sharpe 1Y</th>
                      <th>Sharpe 3Y</th>
                      <th>Sharpe 5Y</th>
                      <th>Vol 1Y (%)</th>
                      <th>Vol 3Y (%)</th>
                      <th>Vol 5Y (%)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.risk.map((row) => (
                      <tr key={`risk-${row.identifier}`}>
                        <td>{repairMojibakeText(row.asset)}</td>
                        <td>{row.benchmark ? repairMojibakeText(row.benchmark) : "-"}</td>
                        <td>{fmtNum(row.sharpe_1y)}</td>
                        <td>{fmtNum(row.sharpe_3y)}</td>
                        <td>{fmtNum(row.sharpe_5y)}</td>
                        <td>{fmtNum(row.vol_1y)}</td>
                        <td>{fmtNum(row.vol_3y)}</td>
                        <td>{fmtNum(row.vol_5y)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {data.dropped_assets.length > 0 && (
            <p className="muted-text">Ativos removidos por falta de dados: {data.dropped_assets.join(", ")}</p>
          )}
        </div>
      )}
      {renderFullscreenChart()}
    </section>
  );
}

