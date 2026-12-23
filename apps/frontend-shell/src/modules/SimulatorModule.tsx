import { useEffect, useMemo, useState } from "react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

import {
  deletePortfolio,
  exportSimulatorPdf,
  getAssetClass,
  getPortfolio,
  listPortfolios,
  renamePortfolio,
  runSimulatorFt,
  savePortfolio
} from "../api/services";
import { AssetLookup } from "../components/AssetLookup";
import { PlotlyDistributionChart } from "../components/PlotlyDistributionChart";
import { PlotlyReturnBarChart } from "../components/PlotlyReturnBarChart";
import { PlotlyLineChart, type PlotlySeries } from "../components/PlotlyLineChart";
import { useAppStore } from "../store/appStore";
import type {
  AssetSuggestion,
  PortfolioAssetInput,
  PortfolioSummary,
  SimulatorFtRunResponse
} from "../types/contracts";

interface SimulatorAssetRow {
  identifier: string;
  name: string;
  asset_type: "funds" | "equities" | "etfs";
  weight: number;
  asset_class: string;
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

function matrixColor(value: number | null): string {
  if (value === null || Number.isNaN(value)) return "transparent";
  const v = Math.max(-1, Math.min(1, value));
  if (v >= 0) {
    const alpha = 0.15 + v * 0.5;
    return `rgba(46, 196, 182, ${alpha.toFixed(3)})`;
  }
  const alpha = 0.15 + Math.abs(v) * 0.5;
  return `rgba(244, 93, 72, ${alpha.toFixed(3)})`;
}

export function SimulatorModule() {
  const simulatorCache = useAppStore((s) => s.simulatorCache);
  const setSimulatorCache = useAppStore((s) => s.setSimulatorCache);

  const [portfolioName, setPortfolioName] = useState(
    () => simulatorCache?.portfolioName ?? "Carteira Padrao"
  );
  const [assets, setAssets] = useState<SimulatorAssetRow[]>(
    () => simulatorCache?.assets ?? []
  );
  const [startDate, setStartDate] = useState(
    () => simulatorCache?.startDate ?? getDefaultStartDate()
  );
  const [initialValue, setInitialValue] = useState(
    () => simulatorCache?.initialValue ?? 10000
  );
  const [rebalanceMonthly, setRebalanceMonthly] = useState(
    () => simulatorCache?.rebalanceMonthly ?? true
  );
  const [closedMonthOnly, setClosedMonthOnly] = useState(
    () => simulatorCache?.closedMonthOnly ?? true
  );
  const [data, setData] = useState<SimulatorFtRunResponse | null>(
    () => simulatorCache?.data ?? null
  );
  const [loading, setLoading] = useState(false);
  const [pdfLoading, setPdfLoading] = useState(false);
  const [pdfTemplate, setPdfTemplate] = useState<"classic" | "light">("classic");
  const [pdfModalOpen, setPdfModalOpen] = useState(false);
  const [saveLoading, setSaveLoading] = useState(false);
  const [fullscreenChart, setFullscreenChart] = useState<string | null>(null);
  const [managerOpen, setManagerOpen] = useState(false);
  const [savedPortfolios, setSavedPortfolios] = useState<PortfolioSummary[]>([]);
  const [portfolioLoading, setPortfolioLoading] = useState(false);
  const [portfolioError, setPortfolioError] = useState("");
  const [editingName, setEditingName] = useState<string | null>(null);
  const [editingValue, setEditingValue] = useState("");
  const [saveMessage, setSaveMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    void loadPortfolios();
  }, []);

  useEffect(() => {
    setSimulatorCache({
      portfolioName,
      assets,
      startDate,
      initialValue,
      rebalanceMonthly,
      closedMonthOnly,
      data
    });
  }, [portfolioName, assets, startDate, initialValue, rebalanceMonthly, closedMonthOnly, data, setSimulatorCache]);

  useEffect(() => {
    assets.forEach((row) => {
      if (!row.asset_class || row.asset_class === "Carregando..." || row.asset_class === "Auto") {
        void hydrateAssetClass(row.identifier);
      }
    });
  }, [assets]);

  const requestAssets = useMemo<PortfolioAssetInput[]>(() => {
    return assets.map((row) => ({
      identifier: row.identifier,
      weight: Number(row.weight),
      asset_class:
        row.asset_class && row.asset_class !== "Carregando..." && row.asset_class !== "Auto"
          ? row.asset_class
          : undefined
    }));
  }, [assets]);

  const weightTotal = useMemo(() => {
    return assets.reduce((sum, row) => sum + (Number(row.weight) || 0), 0);
  }, [assets]);

  const weightStatus = useMemo(() => {
    const diff = 100 - weightTotal;
    if (!assets.length) {
      return {
        className: "weight-status under",
        message: "Total: 0.00% | Faltam 100.00% para 100%"
      };
    }
    if (Math.abs(diff) < 0.01) {
      return {
        className: "weight-status ok",
        message: `Total: ${weightTotal.toFixed(2)}% (ok)`
      };
    }
    if (diff > 0) {
      return {
        className: "weight-status under",
        message: `Faltam ${diff.toFixed(2)}% para 100% (Total: ${weightTotal.toFixed(2)}%)`
      };
    }
    return {
      className: "weight-status over",
      message: `Passou ${Math.abs(diff).toFixed(2)}% acima de 100% (Total: ${weightTotal.toFixed(2)}%)`
    };
  }, [assets.length, weightTotal]);

  const trailingRows = useMemo(() => {
    if (!data) return [];
    return Object.entries(data.trailing_returns);
  }, [data]);

  const portfolioChartData = useMemo(() => {
    if (!data) return [];
    return data.series.map((point) => ({ date: point.date.slice(0, 10), carteira: point.value }));
  }, [data]);

  const drawdownChartData = useMemo(() => {
    if (!data) return [];
    return data.drawdown_series.map((point) => ({ date: point.date.slice(0, 10), drawdown: point.value * 100 }));
  }, [data]);

  const pricesChartData = useMemo(() => {
    if (!data) return [];
    return data.prices_monthly.map((point) => ({ date: point.date.slice(0, 10), ...point.values }));
  }, [data]);

  const base100ChartData = useMemo(() => {
    if (!data) return [];
    return data.performance_base100.map((point) => ({ date: point.date.slice(0, 10), ...point.values }));
  }, [data]);

  const pricesKeys = useMemo(() => {
    if (pricesChartData.length === 0) return [] as string[];
    return Object.keys(pricesChartData[0]).filter((key) => key !== "date");
  }, [pricesChartData]);

  const base100Keys = useMemo(() => {
    if (base100ChartData.length === 0) return [] as string[];
    return Object.keys(base100ChartData[0]).filter((key) => key !== "date");
  }, [base100ChartData]);

  const portfolioSeries = useMemo(
    () => buildSeries(portfolioChartData, ["carteira"], ["#ff8b1a"], { carteira: "Carteira" }),
    [portfolioChartData]
  );
  const drawdownSeries = useMemo(
    () => buildSeries(drawdownChartData, ["drawdown"], ["#f45d48"], { drawdown: "Drawdown (%)" }),
    [drawdownChartData]
  );
  const pricesSeries = useMemo(
    () => buildSeries(pricesChartData, pricesKeys, CHART_COLORS),
    [pricesChartData, pricesKeys]
  );
  const base100Series = useMemo(
    () => buildSeries(base100ChartData, base100Keys, CHART_COLORS),
    [base100ChartData, base100Keys]
  );

  const returnDistribution = useMemo(() => {
    if (!data || data.series.length < 2) return [] as number[];
    const values = data.series.map((point) => point.value);
    const out: number[] = [];
    for (let i = 1; i < values.length; i += 1) {
      const prev = values[i - 1];
      const curr = values[i];
      if (!Number.isFinite(prev) || !Number.isFinite(curr) || prev === 0) continue;
      out.push((curr / prev - 1) * 100);
    }
    return out;
  }, [data]);

  const returnBar = useMemo(() => {
    if (!data || data.series.length < 2) return { dates: [] as string[], values: [] as number[] };
    const dates: string[] = [];
    const values: number[] = [];
    for (let i = 1; i < data.series.length; i += 1) {
      const prev = data.series[i - 1].value;
      const curr = data.series[i].value;
      if (!Number.isFinite(prev) || !Number.isFinite(curr) || prev === 0) continue;
      dates.push(data.series[i].date.slice(0, 10));
      values.push((curr / prev - 1) * 100);
    }
    return { dates, values };
  }, [data]);

  const monthlyMatrix = useMemo(() => {
    if (!data) return { years: [] as number[], months: [] as string[], values: new Map<string, number | null>() };
    const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    const yearSet = new Set<number>();
    const values = new Map<string, number | null>();
    for (const cell of data.monthly_returns) {
      yearSet.add(cell.year);
      values.set(`${cell.year}-${cell.month}`, cell.value);
    }
    const years = Array.from(yearSet).sort((a, b) => a - b);
    return { years, months, values };
  }, [data]);

  async function hydrateAssetClass(identifier: string) {
    try {
      const response = await getAssetClass(identifier);
      const category = response?.category?.trim() ? response.category : "Outros";
      setAssets((prev) =>
        prev.map((row) => {
          if (row.identifier !== identifier) return row;
          if (row.asset_class && row.asset_class !== "Carregando..." && row.asset_class !== "Auto") {
            return row;
          }
          return { ...row, asset_class: category };
        })
      );
    } catch (err) {
      setAssets((prev) =>
        prev.map((row) => {
          if (row.identifier !== identifier) return row;
          if (row.asset_class && row.asset_class !== "Carregando..." && row.asset_class !== "Auto") {
            return row;
          }
          return { ...row, asset_class: "Outros" };
        })
      );
    }
  }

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
    const identifier = item.identifier.toUpperCase();
    setAssets((prev) => {
      const exists = prev.some((row) => row.identifier === identifier);
      if (exists) return prev;
      return [
        ...prev,
        {
          identifier,
          name: item.name,
          asset_type: item.asset_type,
          weight: 0,
          asset_class: "Carregando..."
        }
      ];
    });
    void hydrateAssetClass(identifier);
  }

  function updateAsset(index: number, field: keyof SimulatorAssetRow, value: string | number) {
    setAssets((prev) =>
      prev.map((row, i) => {
        if (i !== index) return row;
        return {
          ...row,
          [field]: value
        };
      })
    );
  }

  function removeAsset(index: number) {
    setAssets((prev) => prev.filter((_, i) => i !== index));
  }

  async function runSimulation() {
    try {
      setLoading(true);
      setError("");
      setSaveMessage("");
      const filteredAssets = requestAssets.filter((row) => row.identifier.trim());
      if (filteredAssets.length === 0) {
        throw new Error("Adicione ao menos um ativo pela busca dinÃ¢mica.");
      }
      const response = await runSimulatorFt({
        assets: filteredAssets,
        start_date: startDate,
        initial_value: Number(initialValue),
        rebalance_monthly: rebalanceMonthly,
        closed_month_only: closedMonthOnly,
        max_cache_age_days: 1
      } as any);
      setData(response);
    } catch (err) {
      setError(String(err));
    } finally {
      setLoading(false);
    }
  }

  async function downloadPdf(templateOverride?: "classic" | "light") {
    try {
      setPdfLoading(true);
      setError("");
      setSaveMessage("");
      const template = templateOverride ?? pdfTemplate;
      setPdfTemplate(template);
      const filteredAssets = requestAssets.filter((row) => row.identifier.trim());
      if (filteredAssets.length === 0) {
        throw new Error("Adicione ao menos um ativo antes de exportar.");
      }
      const blob = await exportSimulatorPdf({
        portfolio_name: portfolioName,
        assets: filteredAssets,
        start_date: startDate,
        initial_value: Number(initialValue),
        rebalance_monthly: rebalanceMonthly,
        closed_month_only: closedMonthOnly,
        template,
        max_cache_age_days: 1
      } as any);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${portfolioName.replace(/\s+/g, "_") || "Carteira"}_relatorio.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(String(err));
    } finally {
      setPdfLoading(false);
    }
  }

  function handlePdfExport(template: "classic" | "light") {
    setPdfModalOpen(false);
    void downloadPdf(template);
  }

  async function saveCurrentPortfolio() {
    try {
      setSaveLoading(true);
      setError("");
      setSaveMessage("");
      const name = portfolioName.trim();
      if (!name) {
        throw new Error("Informe um nome para salvar a carteira.");
      }
      const filteredAssets = requestAssets.filter((row) => row.identifier.trim());
      if (filteredAssets.length === 0) {
        throw new Error("Adicione ao menos um ativo antes de salvar.");
      }
      await savePortfolio({
        name,
        assets: filteredAssets,
        start_date: startDate,
        initial_value: Number(initialValue),
        rebalance_monthly: rebalanceMonthly
      });
      setSaveMessage("Carteira salva.");
      await loadPortfolios();
    } catch (err) {
      setError(String(err));
    } finally {
      setSaveLoading(false);
    }
  }

  async function handleLoadPortfolio(name: string) {
    try {
      setError("");
      setSaveMessage("");
      const payload = await getPortfolio(name);
      setPortfolioName(payload.name || name);
      setStartDate(payload.start_date);
      setInitialValue(Number(payload.initial_value));
      setRebalanceMonthly(Boolean(payload.rebalance_monthly));
      const rows: SimulatorAssetRow[] = (payload.assets || []).map((row) => ({
        identifier: row.identifier.toUpperCase(),
        name: row.identifier.toUpperCase(),
        asset_type: "funds",
        weight: Number(row.weight),
        asset_class:
          row.asset_class && row.asset_class.trim() && row.asset_class.trim().toLowerCase() !== "auto"
            ? row.asset_class
            : "Carregando..."
      }));
      setAssets(rows);
      setData(null);
      rows.forEach((row) => {
        if (!row.asset_class || row.asset_class === "Carregando...") {
          void hydrateAssetClass(row.identifier);
        }
      });
      setSaveMessage("Carteira carregada.");
    } catch (err) {
      setError(String(err));
    }
  }

  async function handleDeletePortfolio(name: string) {
    if (!window.confirm(`Excluir a carteira \"${name}\"?`)) return;
    try {
      setError("");
      await deletePortfolio(name);
      await loadPortfolios();
      if (portfolioName.trim().toLowerCase() === name.trim().toLowerCase()) {
        setSaveMessage("Carteira removida.");
      }
    } catch (err) {
      setError(String(err));
    }
  }

  async function handleRenamePortfolio(oldName: string, newName: string) {
    const trimmed = newName.trim();
    if (!trimmed) {
      setError("Informe um novo nome.");
      return;
    }
    try {
      setError("");
      await renamePortfolio(oldName, trimmed);
      await loadPortfolios();
      if (portfolioName.trim().toLowerCase() === oldName.trim().toLowerCase()) {
        setPortfolioName(trimmed);
      }
      setEditingName(null);
      setEditingValue("");
      setSaveMessage("Carteira renomeada.");
    } catch (err) {
      setError(String(err));
    }
  }

  function renderFullscreenChart() {
    if (!fullscreenChart) return null;
    const close = () => setFullscreenChart(null);
    let title = "";
    let content: JSX.Element | null = null;

    switch (fullscreenChart) {
      case "portfolio":
        title = "Evolucao da carteira";
        content = <PlotlyLineChart series={portfolioSeries} yaxisTitle="Valor" height={620} yaxisType="log" />;
        break;
      case "drawdown":
        title = "Drawdown (%)";
        content = <PlotlyLineChart series={drawdownSeries} yaxisTitle="%" height={620} />;
        break;
      case "returns_bar":
        title = "Retornos mensais";
        content = (
          <PlotlyReturnBarChart
            x={returnBar.dates}
            y={returnBar.values}
            height={620}
            xaxisTitle="Mes"
            yaxisTitle="Retorno (%)"
          />
        );
        break;
      case "prices":
        title = "Precos mensais";
        content = <PlotlyLineChart series={pricesSeries} yaxisTitle="Preco" height={620} />;
        break;
      case "base100":
        title = "Desempenho relativo (base 100)";
        content = <PlotlyLineChart series={base100Series} yaxisTitle="Base 100" height={620} />;
        break;
      case "dist_hist":
        title = "Distribuicao de retornos";
        content = (
          <PlotlyDistributionChart
            values={returnDistribution}
            height={620}
            xaxisTitle="Retorno mensal"
          />
        );
        break;
      case "dist_norm":
        title = "Distribuicao normal (carteira)";
        content = (
          <PlotlyDistributionChart
            values={returnDistribution}
            height={620}
            showNormalCurve
            xaxisTitle="Retorno mensal"
          />
        );
        break;
      case "alloc_asset":
        title = "Alocacao por ativo";
        content = (
          <ResponsiveContainer width="100%" height={520}>
            <PieChart>
              <Pie data={data?.allocations_by_asset ?? []} dataKey="weight" nameKey="label" label={(entry) => `${entry.label}`}>
                {(data?.allocations_by_asset ?? []).map((_, idx) => (
                  <Cell key={`asset-pie-full-${idx}`} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                ))}
              </Pie>
              <Tooltip formatter={(value: number) => `${(value * 100).toFixed(2)}%`} />
            </PieChart>
          </ResponsiveContainer>
        );
        break;
      case "alloc_class":
        title = "Alocacao por classe";
        content = (
          <ResponsiveContainer width="100%" height={520}>
            <PieChart>
              <Pie data={data?.allocations_by_class ?? []} dataKey="weight" nameKey="label" label={(entry) => `${entry.label}`}>
                {(data?.allocations_by_class ?? []).map((_, idx) => (
                  <Cell key={`class-pie-full-${idx}`} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                ))}
              </Pie>
              <Tooltip formatter={(value: number) => `${(value * 100).toFixed(2)}%`} />
            </PieChart>
          </ResponsiveContainer>
        );
        break;
      default:
        break;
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

  return (
    <section>
      <h2>Simulador de Carteiras</h2>

      <div className="card form-card">
        <label className="form-label">
          <span>Nome da carteira</span>
          <input className="text-input" value={portfolioName} onChange={(e) => setPortfolioName(e.target.value)} />
        </label>

        <label className="form-label">
          <span>Buscar e adicionar ativo</span>
          <AssetLookup kind="all" onSelect={addAsset} placeholder="Digite nome, ticker ou ISIN" />
        </label>

        <div className="asset-grid-head">
          <span>Ativo</span>
          <span>Peso (%)</span>
          <span>Classe</span>
          <span>Acao</span>
        </div>
        {assets.map((row, index) => (
          <div className="asset-grid-row" key={`sim-asset-${row.identifier}`}>
            <div className="asset-chip-col">
              <strong>{row.name}</strong>
              <small>{row.identifier}</small>
            </div>
            <input
              className="text-input"
              type="number"
              value={row.weight}
              onChange={(e) => updateAsset(index, "weight", Number(e.target.value))}
            />
            <input
              className="text-input"
              value={row.asset_class}
              onChange={(e) => updateAsset(index, "asset_class", e.target.value)}
              placeholder="Classe"
            />
            <button className="primary-btn danger-btn" onClick={() => removeAsset(index)} type="button">
              Remover
            </button>
          </div>
        ))}

        <div className={weightStatus.className}>{weightStatus.message}</div>

        <div className="form-grid">
          <label className="form-label">
            <span>Data inicial</span>
            <input className="text-input" type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
          </label>
          <label className="form-label">
            <span>Valor inicial</span>
            <input
              className="text-input"
              type="number"
              value={initialValue}
              onChange={(e) => setInitialValue(Number(e.target.value))}
            />
          </label>
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={rebalanceMonthly}
              onChange={(e) => setRebalanceMonthly(e.target.checked)}
            />
            Rebalancear mensalmente
          </label>
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={closedMonthOnly}
              onChange={(e) => setClosedMonthOnly(e.target.checked)}
            />
            Usar apenas mes fechado (ate o fim do mes anterior)
          </label>
        </div>
      </div>

      <div className="form-actions">
        <button className="primary-btn" onClick={runSimulation} disabled={loading}>
          {loading ? "Processando..." : "Rodar simulacao"}
        </button>
        <button
          className="primary-btn"
          onClick={() => setPdfModalOpen(true)}
          disabled={pdfLoading}
          type="button"
        >
          {pdfLoading ? "Gerando PDF..." : "Exportar PDF"}
        </button>
        <button className="primary-btn" onClick={saveCurrentPortfolio} disabled={saveLoading}>
          {saveLoading ? "Salvando..." : "Salvar carteira"}
        </button>
        <button
          className="primary-btn"
          type="button"
          onClick={() => {
            const next = !managerOpen;
            setManagerOpen(next);
            if (next) {
              void loadPortfolios();
            }
          }}
        >
          {managerOpen ? "Fechar gerente" : "Gerenciar carteiras"}
        </button>
      </div>
      {saveMessage && <p className="muted-text">{saveMessage}</p>}
      {error && <p className="error-text">{error}</p>}

      {managerOpen && (
        <div className="card portfolio-manager">
          <div className="card-title">Carteiras salvas</div>
          <div className="portfolio-manager-row header">
            <span>Nome</span>
            <span>Ativos</span>
            <span>AÃ§Ãµes</span>
          </div>
          {savedPortfolios.length === 0 && <div className="muted-text">Nenhuma carteira salva.</div>}
          {savedPortfolios.map((row) => {
            const isEditing = editingName === row.name;
            return (
              <div className="portfolio-manager-row" key={`pm-${row.name}`}>
                <span>{row.name}</span>
                <span>{row.asset_count}</span>
                <div className="portfolio-actions">
                  {isEditing ? (
                    <>
                      <input
                        className="text-input"
                        value={editingValue}
                        onChange={(e) => setEditingValue(e.target.value)}
                        placeholder="Novo nome"
                      />
                      <button
                        className="primary-btn"
                        type="button"
                        onClick={() => handleRenamePortfolio(row.name, editingValue)}
                      >
                        Salvar
                      </button>
                      <button
                        className="primary-btn"
                        type="button"
                        onClick={() => {
                          setEditingName(null);
                          setEditingValue("");
                        }}
                      >
                        Cancelar
                      </button>
                    </>
                  ) : (
                    <>
                      <button className="primary-btn" type="button" onClick={() => handleLoadPortfolio(row.name)}>
                        Carregar
                      </button>
                      <button
                        className="primary-btn"
                        type="button"
                        onClick={() => {
                          setEditingName(row.name);
                          setEditingValue(row.name);
                        }}
                      >
                        Renomear
                      </button>
                      <button
                        className="primary-btn danger-btn"
                        type="button"
                        onClick={() => handleDeletePortfolio(row.name)}
                      >
                        Excluir
                      </button>
                    </>
                  )}
                </div>
              </div>
            );
          })}
          <div className="portfolio-actions">
            <button className="primary-btn" type="button" onClick={loadPortfolios} disabled={portfolioLoading}>
              {portfolioLoading ? "Atualizando..." : "Recarregar"}
            </button>
            {portfolioError && <span className="error-text">{portfolioError}</span>}
          </div>
        </div>
      )}

      {pdfModalOpen && (
        <div className="modal-overlay" onClick={() => setPdfModalOpen(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-title">Selecionar modelo de PDF</div>
            <div className="modal-subtitle">Escolha como deseja exportar a simulacao.</div>
            <div className="modal-actions">
              <button className="primary-btn" type="button" onClick={() => handlePdfExport("classic")}>
                PDF atual
              </button>
              <button className="primary-btn" type="button" onClick={() => handlePdfExport("light")}>
                PDF claro
              </button>
            </div>
            <button className="ghost-btn" type="button" onClick={() => setPdfModalOpen(false)}>
              Cancelar
            </button>
          </div>
        </div>
      )}

      {data && (
        <div className="result-wrap">
          <div className="metric-grid">
            <div className="card">
              <div className="muted-text">CAGR</div>
              <div className="metric">{fmtPct(data.metrics.cagr)}</div>
            </div>
            <div className="card">
              <div className="muted-text">Vol. Anual</div>
              <div className="metric">{fmtPct(data.metrics.vol_annual)}</div>
            </div>
            <div className="card">
              <div className="muted-text">Ãšltimo Valor</div>
              <div className="metric">{fmtNum(data.metrics.last_value)}</div>
            </div>
            <div className="card">
              <div className="muted-text">Max Drawdown</div>
              <div className="metric">{fmtPct(data.metrics.drawdown_min)}</div>
            </div>
          </div>

          <div className="card chart-card">
            <div className="card-title-row">
              <div className="card-title">Evolucao da carteira</div>
              <button className="chart-action-btn" type="button" onClick={() => setFullscreenChart("portfolio")}>Tela cheia</button>
            </div>
            <PlotlyLineChart series={portfolioSeries} yaxisTitle="Valor" height={480} yaxisType="log" />
          </div>

          <div className="card chart-card">
            <div className="card-title-row">
              <div className="card-title">Drawdown (%)</div>
              <button className="chart-action-btn" type="button" onClick={() => setFullscreenChart("drawdown")}>Tela cheia</button>
            </div>
            <PlotlyLineChart series={drawdownSeries} yaxisTitle="%" height={360} />
          </div>

          <div className="card chart-card">
            <div className="card-title-row">
              <div className="card-title">Retornos mensais</div>
              <button className="chart-action-btn" type="button" onClick={() => setFullscreenChart("returns_bar")}>Tela cheia</button>
            </div>
            <PlotlyReturnBarChart x={returnBar.dates} y={returnBar.values} height={280} xaxisTitle="Mes" />
          </div>

          <div className="split-grid">
            <div className="card chart-card">
              <div className="card-title-row">
                <div className="card-title">Distribuicao de retornos</div>
                <button className="chart-action-btn" type="button" onClick={() => setFullscreenChart("dist_hist")}>Tela cheia</button>
              </div>
              <PlotlyDistributionChart values={returnDistribution} height={300} xaxisTitle="Retorno mensal" />
            </div>

            <div className="card chart-card">
              <div className="card-title-row">
                <div className="card-title">Distribuicao normal (carteira)</div>
                <button className="chart-action-btn" type="button" onClick={() => setFullscreenChart("dist_norm")}>Tela cheia</button>
              </div>
              <PlotlyDistributionChart values={returnDistribution} height={300} showNormalCurve xaxisTitle="Retorno mensal" />
            </div>
          </div>

          <div className="split-grid">
            <div className="card chart-card">
              <div className="card-title-row">
                <div className="card-title">Precos mensais</div>
                <button className="chart-action-btn" type="button" onClick={() => setFullscreenChart("prices")}>Tela cheia</button>
              </div>
              <PlotlyLineChart series={pricesSeries} yaxisTitle="Preco" height={300} />
            </div>

            <div className="card chart-card">
              <div className="card-title-row">
                <div className="card-title">Desempenho relativo (base 100)</div>
                <button className="chart-action-btn" type="button" onClick={() => setFullscreenChart("base100")}>Tela cheia</button>
              </div>
              <PlotlyLineChart series={base100Series} yaxisTitle="Base 100" height={300} />
            </div>
          </div>

          <div className="split-grid">
            <div className="card chart-card">
              <div className="card-title-row">
              <div className="card-title">Alocacao por ativo</div>
              <button className="chart-action-btn" type="button" onClick={() => setFullscreenChart("alloc_asset")}>Tela cheia</button>
            </div>
              <ResponsiveContainer width="100%" height={260}>
                <PieChart>
                  <Pie data={data.allocations_by_asset} dataKey="weight" nameKey="label" label={(entry) => `${entry.label}`}>
                    {data.allocations_by_asset.map((_, idx) => (
                      <Cell key={`asset-pie-${idx}`} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip formatter={(value: number) => `${(value * 100).toFixed(2)}%`} />
                </PieChart>
              </ResponsiveContainer>
            </div>

            <div className="card chart-card">
              <div className="card-title-row">
              <div className="card-title">Alocacao por classe</div>
              <button className="chart-action-btn" type="button" onClick={() => setFullscreenChart("alloc_class")}>Tela cheia</button>
            </div>
              <ResponsiveContainer width="100%" height={260}>
                <PieChart>
                  <Pie data={data.allocations_by_class} dataKey="weight" nameKey="label" label={(entry) => `${entry.label}`}>
                    {data.allocations_by_class.map((_, idx) => (
                      <Cell key={`class-pie-${idx}`} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip formatter={(value: number) => `${(value * 100).toFixed(2)}%`} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="card">
            <div className="card-title">CorrelaÃ§Ã£o mensal</div>
            {data.correlation_monthly ? (
              <div className="table-wrap">
                <table className="data-table heatmap-table">
                  <thead>
                    <tr>
                      <th>Ativo</th>
                      {data.correlation_monthly.labels.map((label) => (
                        <th key={`cm-h-${label}`}>{label}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {data.correlation_monthly.labels.map((rowLabel, i) => (
                      <tr key={`cm-r-${rowLabel}`}>
                        <td>{rowLabel}</td>
                        {data.correlation_monthly?.values[i]?.map((value, j) => (
                          <td key={`cm-v-${i}-${j}`} style={{ background: matrixColor(value) }}>
                            {value === null ? "-" : value.toFixed(2)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="muted-text">Sem dados.</div>
            )}
          </div>

          <div className="card">
            <div className="card-title">CorrelaÃ§Ã£o anual</div>
            {data.correlation_annual ? (
              <div className="table-wrap">
                <table className="data-table heatmap-table">
                  <thead>
                    <tr>
                      <th>Ativo</th>
                      {data.correlation_annual.labels.map((label) => (
                        <th key={`ca-h-${label}`}>{label}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {data.correlation_annual.labels.map((rowLabel, i) => (
                      <tr key={`ca-r-${rowLabel}`}>
                        <td>{rowLabel}</td>
                        {data.correlation_annual?.values[i]?.map((value, j) => (
                          <td key={`ca-v-${i}-${j}`} style={{ background: matrixColor(value) }}>
                            {value === null ? "-" : value.toFixed(2)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="muted-text">Sem dados.</div>
            )}
          </div>

          <div className="card">
            <div className="card-title">Retorno mÃªs a mÃªs (%)</div>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Ano</th>
                    {monthlyMatrix.months.map((month) => (
                      <th key={`m-${month}`}>{month}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {monthlyMatrix.years.map((year) => (
                    <tr key={`my-${year}`}>
                      <td>{year}</td>
                      {monthlyMatrix.months.map((month) => {
                        const key = `${year}-${month}`;
                        const value = monthlyMatrix.values.get(key) ?? null;
                        return <td key={key}>{value === null ? "-" : (value * 100).toFixed(2)}</td>;
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="split-grid">
            <div className="card">
              <div className="card-title">Retorno anualizado</div>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Janela</th>
                      <th>Retorno anualizado</th>
                    </tr>
                  </thead>
                  <tbody>
                    {trailingRows.map(([period, value]) => (
                      <tr key={`trail-${period}`}>
                        <td>{period}</td>
                        <td>{fmtPct(value)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="card">
              <div className="card-title">Retorno anual</div>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Ano</th>
                      <th>Retorno</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.annual_returns.map((row) => (
                      <tr key={`year-${row.year}`}>
                        <td>{row.year}</td>
                        <td>{fmtPct(row.value)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <div className="card">
            <div className="card-title">Links FT e classe por ativo</div>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Ativo</th>
                    <th>Identificador</th>
                    <th>Classe</th>
                    <th>Links</th>
                  </tr>
                </thead>
                <tbody>
                  {data.links.map((row) => (
                    <tr key={`link-${row.identifier}`}>
                      <td>{row.asset}</td>
                      <td>{row.identifier}</td>
                      <td>{row.category || "-"}</td>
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
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {data.dropped_assets.length > 0 && (
            <p className="muted-text">Ativos removidos por falta de dados: {data.dropped_assets.join(", ")}</p>
          )}
        </div>
      )}
      {renderFullscreenChart()}
    </section>
  );
}

