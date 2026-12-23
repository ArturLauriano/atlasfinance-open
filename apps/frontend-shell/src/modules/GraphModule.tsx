import { type MouseEvent as ReactMouseEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  getChartSeries,
  getFixedIncomeBondDetail,
  searchChartAssets
} from "../api/services";
import { getCachedChartSeries, getCachedChartSuggestions } from "./graphDataCache";
import {
  TradingLineChart,
  type TradingChartStyle,
  type TradingLineSeries,
  type TradingVisibleRange
} from "../components/TradingLineChart";
import type {
  ChartFeed,
  ChartInstrumentRequest,
  ChartInterval,
  ChartMetric,
  ChartRange,
  ChartSearchItem,
  ChartSeriesItem,
  ChartSeriesResponse,
  FixedIncomeBondDetailResponse
} from "../types/contracts";

const DEFAULT_COLORS = ["#ff8b1a", "#2f7df6", "#17bebb", "#f45d48", "#ffd166"];
const DEFAULT_AREA_FILL_COLOR = "#2f7df6";
const DEFAULT_PRIMARY: SelectedItem = {
  instrument: {
    asset_type: "etfs",
    identifier: "IVV"
  },
  label: "[ETF] iShares Core S&P 500 ETF | IVV"
};
const HEIGHT_STORAGE_KEY = "atlas.graph.height.v1";
const COLORS_STORAGE_KEY = "atlas.graph.colors.v1";
const FILL_COLORS_STORAGE_KEY = "atlas.graph.fillColors.v1";
const BACKFILL_CHUNK_DAYS = 365;
const BACKFILL_MAX_DAYS = 3650;
const BACKFILL_THRESHOLD_DAYS = 45;
const PREFETCH_THRESHOLD_DAYS = 140;
const RANGE_CHANGE_DEBOUNCE_MS = 180;
const ALPACA_LIVE_POLL_MS = 22_000;

interface SelectedItem {
  instrument: ChartInstrumentRequest;
  label: string;
}

interface LoadedWindow {
  fromEpoch: number;
  toEpoch: number;
}

interface PrefetchChunk {
  fromEpoch: number;
  toEpoch: number;
  promise: Promise<ChartSeriesResponse>;
  data: ChartSeriesResponse | null;
}

interface LastPriceItem {
  key: string;
  name: string;
  identifier: string;
  source: string;
  feedUsed?: string | null;
  status: string;
  last: number | null;
  prev: number | null;
  ts: string | null;
  perfWeek: number | null;
  perfMonth: number | null;
  perfSemester: number | null;
  perfYear: number | null;
}

type ComparisonScale = "absolute" | "return_pct" | "base100";
const MONTH_LABELS_PT = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"];
const MONTH_LABELS_EN_TO_PT: Record<string, string> = {
  Jan: "Jan",
  Feb: "Fev",
  Mar: "Mar",
  Apr: "Abr",
  May: "Mai",
  Jun: "Jun",
  Jul: "Jul",
  Aug: "Ago",
  Sep: "Set",
  Oct: "Out",
  Nov: "Nov",
  Dec: "Dez"
};

interface MonthlyReturnMatrix {
  years: number[];
  values: Map<string, number | null>;
  yearly: Map<number, number | null>;
}

function normalizeComparisonPoints(
  points: TradingLineSeries["points"],
  scale: ComparisonScale
): TradingLineSeries["points"] {
  if (scale === "absolute") return points;
  let base: number | null = null;
  const out: TradingLineSeries["points"] = [];
  for (const point of points) {
    const value = point.value;
    if (base === null && value !== null && Number.isFinite(value) && value !== 0) {
      base = value;
    }
    if (base === null || value === null || !Number.isFinite(value)) {
      out.push({ ts: point.ts, value: null });
      continue;
    }
    if (scale === "base100") {
      out.push({ ts: point.ts, value: (value / base) * 100 });
      continue;
    }
    out.push({ ts: point.ts, value: ((value - base) / base) * 100 });
  }
  return out;
}

function instrumentKey(value: ChartInstrumentRequest): string {
  return `${value.asset_type}|${value.identifier.trim().toUpperCase()}|${(value.bond_type ?? "").toUpperCase()}`;
}

function toInstrument(item: ChartSearchItem): ChartInstrumentRequest {
  return {
    asset_type: item.asset_type,
    identifier: item.identifier,
    bond_type: item.bond_type ?? undefined,
    source_hint: item.source ?? undefined
  };
}

function parseEpoch(ts: string): number | null {
  const value = Date.parse(ts);
  if (!Number.isFinite(value)) return null;
  return Math.floor(value / 1000);
}

function getStoredHeight(): number {
  if (typeof window === "undefined") return 560;
  const raw = window.localStorage.getItem(HEIGHT_STORAGE_KEY);
  const parsed = raw ? Number(raw) : Number.NaN;
  if (!Number.isFinite(parsed)) return 560;
  return Math.max(380, Math.min(900, Math.floor(parsed)));
}

function getStoredColors(): Record<string, string> {
  if (typeof window === "undefined") return {};
  const raw = window.localStorage.getItem(COLORS_STORAGE_KEY);
  if (!raw) return {};
  try {
    const parsed = JSON.parse(raw) as Record<string, string>;
    if (!parsed || typeof parsed !== "object") return {};
    return parsed;
  } catch {
    return {};
  }
}

function getStoredFillColors(): Record<string, string> {
  if (typeof window === "undefined") return {};
  const raw = window.localStorage.getItem(FILL_COLORS_STORAGE_KEY);
  if (!raw) return {};
  try {
    const parsed = JSON.parse(raw) as Record<string, string>;
    if (!parsed || typeof parsed !== "object") return {};
    return parsed;
  } catch {
    return {};
  }
}

function extractWindow(payload: ChartSeriesResponse | null): LoadedWindow | null {
  if (!payload) return null;
  let minEpoch = Number.POSITIVE_INFINITY;
  let maxEpoch = Number.NEGATIVE_INFINITY;
  for (const row of payload.series ?? []) {
    for (const point of row.points ?? []) {
      const epoch = parseEpoch(point.ts);
      if (epoch === null) continue;
      minEpoch = Math.min(minEpoch, epoch);
      maxEpoch = Math.max(maxEpoch, epoch);
    }
  }
  if (!Number.isFinite(minEpoch) || !Number.isFinite(maxEpoch) || minEpoch >= maxEpoch) return null;
  return { fromEpoch: minEpoch, toEpoch: maxEpoch };
}

function mergeSeriesRows(current: ChartSeriesItem, incoming: ChartSeriesItem): ChartSeriesItem {
  const map = new Map<string, number | null>();
  for (const point of incoming.points ?? []) {
    map.set(point.ts, point.value ?? null);
  }
  for (const point of current.points ?? []) {
    map.set(point.ts, point.value ?? null);
  }
  const points = Array.from(map.entries())
    .map(([ts, value]) => ({ ts, value }))
    .sort((a, b) => Date.parse(a.ts) - Date.parse(b.ts));

  const status =
    current.status === "ok" || incoming.status === "ok"
      ? "ok"
      : current.status === "fallback" || incoming.status === "fallback"
        ? "fallback"
        : "error";

  return {
    ...current,
    status,
    message: current.message ?? incoming.message ?? null,
    points
  };
}

function mergeSeriesPayload(current: ChartSeriesResponse | null, incoming: ChartSeriesResponse): ChartSeriesResponse {
  if (!current) return incoming;
  const incomingByKey = new Map<string, ChartSeriesItem>();
  for (const row of incoming.series ?? []) {
    incomingByKey.set(instrumentKey(row.instrument), row);
  }

  const merged: ChartSeriesItem[] = [];
  for (const row of current.series ?? []) {
    const key = instrumentKey(row.instrument);
    const next = incomingByKey.get(key);
    if (!next) {
      merged.push(row);
      continue;
    }
    merged.push(mergeSeriesRows(row, next));
    incomingByKey.delete(key);
  }

  for (const extra of incomingByKey.values()) {
    merged.push(extra);
  }

  return { series: merged };
}

function buildLastPrice(row: ChartSeriesItem, name: string): LastPriceItem {
  let last: number | null = null;
  let prev: number | null = null;
  let ts: string | null = null;
  const points = row.points ?? [];
  for (let idx = points.length - 1; idx >= 0; idx -= 1) {
    const value = points[idx].value ?? null;
    if (value === null || !Number.isFinite(value)) continue;
    if (last === null) {
      last = value;
      ts = points[idx].ts;
      continue;
    }
    prev = value;
    break;
  }
  return {
    key: instrumentKey(row.instrument),
    name,
    identifier: row.instrument.identifier,
    source: row.source,
    feedUsed: row.feed_used,
    status: row.status,
    last,
    prev,
    ts,
    perfWeek: calculatePeriodPerformance(points, 7),
    perfMonth: calculatePeriodPerformance(points, 30),
    perfSemester: calculatePeriodPerformance(points, 182),
    perfYear: calculatePeriodPerformance(points, 365)
  };
}

function getSortedValidPoints(points: ChartSeriesItem["points"]): Array<{ ts: string; value: number }> {
  const out: Array<{ ts: string; value: number }> = [];
  for (const point of points ?? []) {
    const value = point.value ?? null;
    if (value === null || !Number.isFinite(value)) continue;
    if (!Number.isFinite(Date.parse(point.ts))) continue;
    out.push({ ts: point.ts, value });
  }
  out.sort((a, b) => Date.parse(a.ts) - Date.parse(b.ts));
  return out;
}

function pickValueAtOrBefore(points: Array<{ ts: string; value: number }>, targetEpochMs: number): number | null {
  for (let idx = points.length - 1; idx >= 0; idx -= 1) {
    const epoch = Date.parse(points[idx].ts);
    if (!Number.isFinite(epoch)) continue;
    if (epoch <= targetEpochMs) {
      return points[idx].value;
    }
  }
  return null;
}

function calculatePeriodPerformance(points: ChartSeriesItem["points"], days: number): number | null {
  const valid = getSortedValidPoints(points);
  if (valid.length < 2) return null;
  const endValue = valid[valid.length - 1].value;
  const endEpoch = Date.parse(valid[valid.length - 1].ts);
  if (!Number.isFinite(endEpoch) || !Number.isFinite(endValue)) return null;
  const startValue = pickValueAtOrBefore(valid, endEpoch - days * 24 * 60 * 60 * 1000);
  if (startValue === null || !Number.isFinite(startValue) || startValue === 0) return null;
  return ((endValue - startValue) / startValue) * 100;
}

function calculateDraggedPerformance(points: ChartSeriesItem["points"], fromEpoch: number, toEpoch: number): number | null {
  if (fromEpoch >= toEpoch) return null;
  const valid = getSortedValidPoints(points);
  if (valid.length < 2) return null;

  const startValue = pickValueAtOrBefore(valid, fromEpoch * 1000);
  const endValue = pickValueAtOrBefore(valid, toEpoch * 1000);
  if (startValue === null || endValue === null || startValue === 0) return null;
  return ((endValue - startValue) / startValue) * 100;
}

function buildMonthlyReturnMatrix(row: ChartSeriesItem | null): MonthlyReturnMatrix {
  const values = new Map<string, number | null>();
  const yearly = new Map<number, number | null>();
  const years = new Set<number>();
  for (const item of row?.monthly_returns ?? []) {
    const monthLabel = MONTH_LABELS_EN_TO_PT[String(item.month ?? "").trim()] ?? String(item.month ?? "").trim();
    if (!monthLabel) continue;
    values.set(`${item.year}-${monthLabel}`, item.value ?? null);
    years.add(item.year);
  }
  for (const item of row?.annual_returns ?? []) {
    yearly.set(item.year, item.value ?? null);
    years.add(item.year);
  }
  return { years: Array.from(years).sort((a, b) => b - a), values, yearly };
}

export function GraphModule() {
  const [searchMode, setSearchMode] = useState<"primary" | "compare">("primary");
  const [searchInput, setSearchInput] = useState("");
  const [suggestions, setSuggestions] = useState<ChartSearchItem[]>([]);
  const [suggestLoading, setSuggestLoading] = useState(false);
  const [suggestOpen, setSuggestOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const suggestWrapRef = useRef<HTMLDivElement | null>(null);

  const [primary, setPrimary] = useState<SelectedItem | null>(DEFAULT_PRIMARY);
  const [compare, setCompare] = useState<SelectedItem[]>([]);

  const [metric, setMetric] = useState<ChartMetric>("price");
  const [interval, setInterval] = useState<ChartInterval>("1D");
  const [chartStyle, setChartStyle] = useState<TradingChartStyle>("line");
  const [comparisonScale, setComparisonScale] = useState<ComparisonScale>("absolute");
  const range: ChartRange = "1Y";
  const feed: ChartFeed = "iex";

  const [seriesPayload, setSeriesPayload] = useState<ChartSeriesResponse | null>(null);
  const [seriesLoading, setSeriesLoading] = useState(false);
  const [seriesError, setSeriesError] = useState("");
  const [loadedWindow, setLoadedWindow] = useState<LoadedWindow | null>(null);
  const [backfillLoading, setBackfillLoading] = useState(false);
  const [viewportToken, setViewportToken] = useState(0);

  const [detail, setDetail] = useState<FixedIncomeBondDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");

  const [chartHeight, setChartHeight] = useState<number>(() => getStoredHeight());
  const [colorByInstrument, setColorByInstrument] = useState<Record<string, string>>(() => getStoredColors());
  const [fillColorByInstrument, setFillColorByInstrument] = useState<Record<string, string>>(() => getStoredFillColors());
  const [draggedRangePerf, setDraggedRangePerf] = useState<{
    fromEpoch: number;
    toEpoch: number;
    performance: number | null;
  } | null>(null);
  const [showMonthlyReturns, setShowMonthlyReturns] = useState(false);

  const loadedWindowRef = useRef<LoadedWindow | null>(null);
  const backfillLockRef = useRef(false);
  const lastBackfillAtRef = useRef(0);
  const resizeRef = useRef<{ startY: number; startHeight: number } | null>(null);
  const seriesControllerRef = useRef<AbortController | null>(null);
  const suggestControllerRef = useRef<AbortController | null>(null);
  const livePollControllerRef = useRef<AbortController | null>(null);
  const livePollLockRef = useRef(false);
  const prefetchChunkRef = useRef<PrefetchChunk | null>(null);
  const visibleDebounceRef = useRef(0);
  const contextKeyRef = useRef("");
  const previousCompareCountRef = useRef(0);

  const minBackfillEpoch = useMemo(() => {
    const nowEpoch = Math.floor(Date.now() / 1000);
    return nowEpoch - BACKFILL_MAX_DAYS * 24 * 60 * 60;
  }, []);

  const canYield = primary?.instrument.asset_type === "fixed_income";
  const activeMetric: ChartMetric = metric === "yield" && !canYield ? "price" : metric;
  const canAutoInterval = primary?.instrument.asset_type === "equities" || primary?.instrument.asset_type === "etfs";
  const effectiveInterval =
    primary?.instrument.asset_type === "funds" ||
    primary?.instrument.asset_type === "fixed_income" ||
    primary?.instrument.asset_type === "other"
      ? "1D"
      : interval;
  const contextKey = useMemo(
    () =>
      [
        primary ? instrumentKey(primary.instrument) : "none",
        compare.map((item) => instrumentKey(item.instrument)).join(","),
        activeMetric,
        range,
        effectiveInterval,
        feed
      ].join("|"),
    [primary, compare, activeMetric, range, effectiveInterval, feed]
  );
  const chartRenderKey = useMemo(
    () => `${contextKey}|${chartStyle}|${comparisonScale}`,
    [contextKey, chartStyle, comparisonScale]
  );

  useEffect(() => {
    loadedWindowRef.current = loadedWindow;
  }, [loadedWindow]);

  useEffect(() => {
    contextKeyRef.current = contextKey;
    prefetchChunkRef.current = null;
  }, [contextKey]);

  useEffect(() => {
    setDraggedRangePerf(null);
  }, [contextKey]);

  useEffect(
    () => () => {
      seriesControllerRef.current?.abort();
      suggestControllerRef.current?.abort();
      livePollControllerRef.current?.abort();
    },
    []
  );

  useEffect(() => {
    function handleOutside(ev: MouseEvent) {
      if (!suggestWrapRef.current) return;
      if (!suggestWrapRef.current.contains(ev.target as Node)) {
        setSuggestOpen(false);
        setActiveIndex(-1);
      }
    }
    window.addEventListener("mousedown", handleOutside);
    return () => window.removeEventListener("mousedown", handleOutside);
  }, []);

  useEffect(() => {
    function onMouseMove(ev: MouseEvent) {
      if (!resizeRef.current) return;
      const delta = ev.clientY - resizeRef.current.startY;
      const next = Math.max(380, Math.min(900, Math.floor(resizeRef.current.startHeight + delta)));
      setChartHeight(next);
    }

    function onMouseUp() {
      if (!resizeRef.current) return;
      resizeRef.current = null;
      if (typeof window !== "undefined") {
        window.localStorage.setItem(HEIGHT_STORAGE_KEY, String(chartHeight));
      }
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
    }

    if (!resizeRef.current) return;
    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
    return () => {
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
    };
  }, [chartHeight]);

  useEffect(() => {
    setActiveIndex(-1);
  }, [suggestions.length, searchInput]);

  useEffect(() => {
    const currentCount = compare.length;
    const previousCount = previousCompareCountRef.current;
    if (previousCount === 0 && currentCount > 0 && comparisonScale === "absolute") {
      setComparisonScale("return_pct");
    }
    if (previousCount > 0 && currentCount === 0 && comparisonScale !== "absolute") {
      setComparisonScale("absolute");
    }
    previousCompareCountRef.current = currentCount;
  }, [compare.length, comparisonScale]);

  useEffect(() => {
    if (metric !== "yield") return;
    if (comparisonScale !== "absolute") {
      setComparisonScale("absolute");
    }
    if (chartStyle === "candles") {
      setChartStyle("line");
    }
  }, [metric, comparisonScale, chartStyle]);

  useEffect(() => {
    const query = searchInput.trim();
    if (query.length < 1) {
      setSuggestions([]);
      setSuggestLoading(false);
      return;
    }

    const controller = new AbortController();
    suggestControllerRef.current?.abort();
    suggestControllerRef.current = controller;
    const suggestKind = activeMetric === "yield" ? "fixed-income" : "all";
    const timer = window.setTimeout(async () => {
      try {
        setSuggestLoading(true);
        const out = await getCachedChartSuggestions(query, suggestKind, 12, searchChartAssets, {
          signal: controller.signal
        });
        if (controller.signal.aborted) return;
        setSuggestions(out.items ?? []);
        setSuggestOpen(true);
      } catch (err) {
        if (controller.signal.aborted) return;
        if (String(err).includes("AbortError")) return;
        setSuggestions([]);
      } finally {
        if (!controller.signal.aborted) setSuggestLoading(false);
      }
    }, 250);

    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [searchInput, activeMetric]);

  useEffect(() => {
    if (metric === "yield" && !canYield) {
      setMetricWithReset("price");
    }
  }, [metric, canYield]);

  useEffect(() => {
    if (metric !== "yield") return;
    setCompare((current) => current.filter((item) => item.instrument.asset_type === "fixed_income"));
  }, [metric]);

  useEffect(() => {
    // Ao alternar price/yield, limpamos a serie atual para evitar a impressao
    // de que o grafico "nao mudou" enquanto a nova consulta conclui.
    setSeriesPayload(null);
    setLoadedWindow(null);
    setSeriesError("");
    setBackfillLoading(false);
    backfillLockRef.current = false;
    prefetchChunkRef.current = null;
  }, [metric]);

  useEffect(() => {
    if (!primary) {
      seriesControllerRef.current?.abort();
      setSeriesPayload(null);
      setLoadedWindow(null);
      setSeriesError("");
      setSeriesLoading(false);
      setBackfillLoading(false);
      backfillLockRef.current = false;
      prefetchChunkRef.current = null;
      return;
    }

    const controller = new AbortController();
    seriesControllerRef.current?.abort();
    seriesControllerRef.current = controller;
    setSeriesLoading(true);
    setBackfillLoading(false);
    setSeriesError("");
    backfillLockRef.current = false;
    prefetchChunkRef.current = null;

    const rawInstruments = [primary.instrument, ...compare.map((item) => item.instrument)].slice(0, 5);
    const instruments =
      activeMetric === "yield"
        ? rawInstruments.filter((item) => item.asset_type === "fixed_income")
        : rawInstruments;

    if (instruments.length === 0) {
      setSeriesPayload(null);
      setLoadedWindow(null);
      setSeriesLoading(false);
      return () => controller.abort();
    }

    const requestPayload = {
      instruments,
      metric: activeMetric,
      range,
      interval: effectiveInterval,
      feed
    };
    const loadSeries =
      activeMetric === "yield"
        ? getChartSeries(requestPayload, { signal: controller.signal })
        : getCachedChartSeries(requestPayload, getChartSeries, { signal: controller.signal });

    loadSeries
      .then((out) => {
        if (controller.signal.aborted) return;
        setSeriesPayload(out);
        setLoadedWindow(extractWindow(out));
        setViewportToken((current) => current + 1);
      })
      .catch((err) => {
        if (controller.signal.aborted) return;
        if (String(err).includes("AbortError")) return;
        setSeriesError(String(err));
      })
      .finally(() => {
        if (!controller.signal.aborted) setSeriesLoading(false);
      });

    return () => {
      controller.abort();
    };
  }, [primary, compare, metric, activeMetric, range, effectiveInterval, feed]);

  useEffect(() => {
    if (!primary || primary.instrument.asset_type !== "fixed_income") {
      setDetail(null);
      setDetailLoading(false);
      setDetailError("");
      return;
    }
    let mounted = true;
    setDetailLoading(true);
    setDetailError("");
    getFixedIncomeBondDetail(primary.instrument.bond_type ?? "CA", primary.instrument.identifier)
      .then((out) => {
        if (!mounted) return;
        setDetail(out);
      })
      .catch((err) => {
        if (!mounted) return;
        setDetailError(String(err));
      })
      .finally(() => {
        if (mounted) setDetailLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [primary]);

  useEffect(() => {
    if (activeMetric !== "price") {
      livePollControllerRef.current?.abort();
      livePollLockRef.current = false;
      return;
    }
    if (!seriesPayload?.series?.length) return;

    const alpacaRows = (seriesPayload.series ?? []).filter(
      (row) => row.source === "alpaca" && (row.instrument.asset_type === "equities" || row.instrument.asset_type === "etfs")
    );
    if (alpacaRows.length === 0) {
      livePollControllerRef.current?.abort();
      livePollLockRef.current = false;
      return;
    }

    const pollWindowDays = effectiveInterval === "15Min" ? 5 : effectiveInterval === "1H" ? 30 : 14;

    const timer = window.setInterval(() => {
      if (livePollLockRef.current) return;
      if (seriesLoading || backfillLoading) return;

      const requestContextKey = contextKeyRef.current;
      const now = new Date();
      const from = new Date(now.getTime() - pollWindowDays * 24 * 60 * 60 * 1000);
      const instruments = alpacaRows.map((row) => ({
        asset_type: row.instrument.asset_type,
        identifier: row.instrument.identifier,
        bond_type: row.instrument.bond_type ?? undefined,
        source_hint: row.instrument.source_hint ?? "alpaca"
      }));
      if (instruments.length === 0) return;

      livePollControllerRef.current?.abort();
      const controller = new AbortController();
      livePollControllerRef.current = controller;
      livePollLockRef.current = true;

      getChartSeries(
        {
          instruments,
          metric: "price",
          range,
          interval: effectiveInterval,
          feed,
          from_ts: from.toISOString(),
          to_ts: now.toISOString()
        },
        { signal: controller.signal }
      )
        .then((out) => {
          if (controller.signal.aborted) return;
          if (contextKeyRef.current !== requestContextKey) return;
          setSeriesPayload((current) => mergeSeriesPayload(current, out));
          setLoadedWindow((current) => {
            const incoming = extractWindow(out);
            if (!incoming) return current;
            if (!current) return incoming;
            return {
              fromEpoch: Math.min(current.fromEpoch, incoming.fromEpoch),
              toEpoch: Math.max(current.toEpoch, incoming.toEpoch)
            };
          });
        })
        .catch((err) => {
          if (controller.signal.aborted) return;
          if (String(err).includes("AbortError")) return;
        })
        .finally(() => {
          if (livePollControllerRef.current === controller) {
            livePollLockRef.current = false;
          }
        });
    }, ALPACA_LIVE_POLL_MS);

    return () => {
      window.clearInterval(timer);
      livePollControllerRef.current?.abort();
      livePollLockRef.current = false;
    };
  }, [seriesPayload, activeMetric, effectiveInterval, feed, range, seriesLoading, backfillLoading]);

  const labelByKey = useMemo(() => {
    const map = new Map<string, string>();
    if (primary) map.set(instrumentKey(primary.instrument), primary.label);
    for (const item of compare) map.set(instrumentKey(item.instrument), item.label);
    return map;
  }, [primary, compare]);

  const activeInstruments = useMemo(() => {
    const out: SelectedItem[] = [];
    if (primary) out.push(primary);
    out.push(...compare);
    return out;
  }, [primary, compare]);

  const chartSeries = useMemo(() => {
    const rows = seriesPayload?.series ?? [];
    const out: TradingLineSeries[] = [];
    rows.forEach((row, idx) => {
      const key = instrumentKey(row.instrument);
      const name = labelByKey.get(key) ?? key;
      const rawPoints = (row.points ?? []).map((point) => ({
        ts: point.ts,
        value: point.value ?? null,
        open: point.open ?? null,
        high: point.high ?? null,
        low: point.low ?? null,
        close: point.close ?? null
      }));
      const points = normalizeComparisonPoints(rawPoints, comparisonScale);
      out.push({
        id: key,
        name,
        points,
        color: colorByInstrument[key] ?? DEFAULT_COLORS[idx % DEFAULT_COLORS.length],
        fillColor: fillColorByInstrument[key] ?? DEFAULT_AREA_FILL_COLOR,
        style: "solid"
      });
    });
    return out;
  }, [seriesPayload, labelByKey, colorByInstrument, fillColorByInstrument, comparisonScale]);

  const primarySeriesRow = useMemo(() => {
    if (!primary) return null;
    const key = instrumentKey(primary.instrument);
    return (seriesPayload?.series ?? []).find((row) => instrumentKey(row.instrument) === key) ?? null;
  }, [primary, seriesPayload]);

  const lastPriceItems = useMemo(() => {
    const rows = seriesPayload?.series ?? [];
    return rows.map((row) => {
      const key = instrumentKey(row.instrument);
      const name = labelByKey.get(key) ?? row.instrument.identifier;
      return buildLastPrice(row, name);
    });
  }, [seriesPayload, labelByKey]);

  const displayedChartStyle: TradingChartStyle =
    comparisonScale === "absolute" ? chartStyle : chartStyle === "candles" ? "line" : chartStyle;

  const monthlyReturnMatrix = useMemo(() => {
    return buildMonthlyReturnMatrix(primarySeriesRow);
  }, [primarySeriesRow]);

  const handleVisibleRangeChange = useCallback(
    (visible: TradingVisibleRange) => {
      const now = Date.now();
      if (now - visibleDebounceRef.current < RANGE_CHANGE_DEBOUNCE_MS) return;
      visibleDebounceRef.current = now;
      if (!primary) return;

      if (canAutoInterval) {
        const spanDays = (visible.toEpoch - visible.fromEpoch) / (24 * 60 * 60);
        const nextInterval: ChartInterval = spanDays <= 35 ? "15Min" : spanDays <= 240 ? "1H" : "1D";
        if (nextInterval !== interval) {
          setInterval(nextInterval);
        }
      }

      if (effectiveInterval !== "1D") return;
      const currentWindow = loadedWindowRef.current;
      if (!currentWindow) return;
      if (currentWindow.fromEpoch <= minBackfillEpoch) return;

      const rawInstruments = [primary.instrument, ...compare.map((item) => item.instrument)].slice(0, 5);
      const instruments =
        activeMetric === "yield"
          ? rawInstruments.filter((item) => item.asset_type === "fixed_income")
          : rawInstruments;
      if (instruments.length === 0) return;
      const chunkToEpoch = currentWindow.fromEpoch;
      const chunkFromEpoch = Math.max(
        minBackfillEpoch,
        chunkToEpoch - BACKFILL_CHUNK_DAYS * 24 * 60 * 60
      );
      if (chunkFromEpoch >= chunkToEpoch) return;

      const requestContextKey = contextKey;
      const buildChunkPayload = () => ({
        instruments,
        metric: activeMetric,
        range,
        interval: effectiveInterval,
        feed,
        from_ts: new Date(chunkFromEpoch * 1000).toISOString(),
        to_ts: new Date(chunkToEpoch * 1000).toISOString()
      });

      const prefetchTriggerEpoch = currentWindow.fromEpoch + PREFETCH_THRESHOLD_DAYS * 24 * 60 * 60;
      if (visible.fromEpoch <= prefetchTriggerEpoch) {
        const existingPrefetch = prefetchChunkRef.current;
        const sameChunk =
          existingPrefetch &&
          existingPrefetch.fromEpoch === chunkFromEpoch &&
          existingPrefetch.toEpoch === chunkToEpoch;
        if (!sameChunk) {
          const prefetchPromise = getCachedChartSeries(buildChunkPayload(), getChartSeries)
            .then((out) => {
              const currentPrefetch = prefetchChunkRef.current;
              if (
                currentPrefetch &&
                currentPrefetch.fromEpoch === chunkFromEpoch &&
                currentPrefetch.toEpoch === chunkToEpoch &&
                contextKeyRef.current === requestContextKey
              ) {
                currentPrefetch.data = out;
              }
              return out;
            })
            .catch((err) => {
              const currentPrefetch = prefetchChunkRef.current;
              if (
                currentPrefetch &&
                currentPrefetch.fromEpoch === chunkFromEpoch &&
                currentPrefetch.toEpoch === chunkToEpoch
              ) {
                prefetchChunkRef.current = null;
              }
              throw err;
            });
          prefetchChunkRef.current = {
            fromEpoch: chunkFromEpoch,
            toEpoch: chunkToEpoch,
            promise: prefetchPromise,
            data: null
          };
        }
      }

      const thresholdEpoch = currentWindow.fromEpoch + BACKFILL_THRESHOLD_DAYS * 24 * 60 * 60;
      if (visible.fromEpoch > thresholdEpoch) return;
      if (backfillLockRef.current) return;

      if (now - lastBackfillAtRef.current < 900) return;
      lastBackfillAtRef.current = now;

      backfillLockRef.current = true;
      setBackfillLoading(true);

      const prefetched = prefetchChunkRef.current;
      const canReusePrefetch =
        prefetched && prefetched.fromEpoch === chunkFromEpoch && prefetched.toEpoch === chunkToEpoch;
      const request = canReusePrefetch ? prefetched.promise : getCachedChartSeries(buildChunkPayload(), getChartSeries);
      if (canReusePrefetch) {
        prefetchChunkRef.current = null;
      }

      request
        .then((out) => {
          if (contextKeyRef.current !== requestContextKey) return;
          setSeriesPayload((current) => mergeSeriesPayload(current, out));
          setLoadedWindow((current) => {
            if (!current) {
              return {
                fromEpoch: chunkFromEpoch,
                toEpoch: chunkToEpoch
              };
            }
            return {
              fromEpoch: Math.min(current.fromEpoch, chunkFromEpoch),
              toEpoch: Math.max(current.toEpoch, chunkToEpoch)
            };
          });
        })
        .catch((err) => {
          if (contextKeyRef.current !== requestContextKey) return;
          setSeriesError(String(err));
        })
        .finally(() => {
          backfillLockRef.current = false;
          setBackfillLoading(false);
        });
    },
    [
      primary,
      compare,
      activeMetric,
      range,
      effectiveInterval,
      feed,
      canAutoInterval,
      interval,
      minBackfillEpoch,
      contextKey
    ]
  );

  function applySelection(item: ChartSearchItem) {
    const selected: SelectedItem = { instrument: toInstrument(item), label: item.label };
    const selectedKey = instrumentKey(selected.instrument);
    const selectedIsFixedIncome = selected.instrument.asset_type === "fixed_income";

    if (activeMetric === "yield" && !selectedIsFixedIncome && searchMode === "compare") {
      setSearchInput("");
      setSuggestOpen(false);
      return;
    }

    if (activeMetric === "yield" && !selectedIsFixedIncome && searchMode === "primary") {
      setMetricWithReset("price");
    }

    if (searchMode === "primary" || !primary) {
      setPrimary(selected);
      setCompare((current) => current.filter((row) => instrumentKey(row.instrument) !== selectedKey));
      setSearchInput("");
      setSuggestOpen(false);
      return;
    }

    if (compare.length >= 4) {
      setSearchInput("");
      setSuggestOpen(false);
      return;
    }

    if (primary && instrumentKey(primary.instrument) === selectedKey) {
      setSearchInput("");
      setSuggestOpen(false);
      return;
    }

    setCompare((current) => {
      if (current.some((row) => instrumentKey(row.instrument) === selectedKey)) {
        return current;
      }
      return [...current, selected];
    });
    setSearchInput("");
    setSuggestOpen(false);
  }

  function removeCompare(key: string) {
    setCompare((current) => current.filter((item) => instrumentKey(item.instrument) !== key));
  }

  function clearPrimary() {
    setPrimary(null);
    setCompare([]);
    setSeriesPayload(null);
    setLoadedWindow(null);
    setDetail(null);
    setDetailError("");
  }

  function startResize(ev: ReactMouseEvent<HTMLButtonElement>) {
    resizeRef.current = {
      startY: ev.clientY,
      startHeight: chartHeight
    };
  }

  function setMetricWithReset(next: ChartMetric) {
    if (next === metric) return;
    seriesControllerRef.current?.abort();
    livePollControllerRef.current?.abort();
    livePollLockRef.current = false;
    backfillLockRef.current = false;
    prefetchChunkRef.current = null;
    loadedWindowRef.current = null;
    setSeriesPayload(null);
    setLoadedWindow(null);
    setSeriesError("");
    setSeriesLoading(false);
    setBackfillLoading(false);
    setMetric(next);
  }

  function recenterChartView() {
    setViewportToken((current) => current + 1);
    setDraggedRangePerf(null);
  }

  function updateSeriesColor(key: string, color: string) {
    const next = {
      ...colorByInstrument,
      [key]: color
    };
    setColorByInstrument(next);
    if (typeof window !== "undefined") {
      window.localStorage.setItem(COLORS_STORAGE_KEY, JSON.stringify(next));
    }
  }

  function updateSeriesFillColor(key: string, color: string) {
    const next = {
      ...fillColorByInstrument,
      [key]: color
    };
    setFillColorByInstrument(next);
    if (typeof window !== "undefined") {
      window.localStorage.setItem(FILL_COLORS_STORAGE_KEY, JSON.stringify(next));
    }
  }

  const handleSelectionDragChange = useCallback(
    (range: TradingVisibleRange | null) => {
      if (!range || !primarySeriesRow) {
        setDraggedRangePerf(null);
        return;
      }
      const performance = calculateDraggedPerformance(primarySeriesRow.points, range.fromEpoch, range.toEpoch);
      setDraggedRangePerf({ fromEpoch: range.fromEpoch, toEpoch: range.toEpoch, performance });
    },
    [primarySeriesRow]
  );

  return (
    <section className="graph-shell">
      <div className="quotes-wei-head">
        <div>
          <h2>Grafico</h2>
        </div>
        <div className="quotes-wei-meta">
          <div>Principal: {primary ? primary.instrument.identifier : "-"}</div>
          <div>Comparar: {compare.length}/4</div>
        </div>
      </div>

      <div className="card graph-controls">
        <div className="graph-search-mode">
          <button
            type="button"
            className={`bonds-chip${searchMode === "primary" ? " active" : ""}`}
            onClick={() => setSearchMode("primary")}
          >
            Selecionar principal
          </button>
          <button
            type="button"
            className={`bonds-chip${searchMode === "compare" ? " active" : ""}`}
            onClick={() => setSearchMode("compare")}
            disabled={!primary}
          >
            Adicionar comparativo
          </button>
        </div>

        <div className="chip-row">
          {primary && (
            <button type="button" className="asset-chip active" onClick={clearPrimary}>
              Principal: {primary.instrument.identifier} x
            </button>
          )}
          {compare.map((item) => {
            const key = instrumentKey(item.instrument);
            return (
              <button key={key} type="button" className="asset-chip active" onClick={() => removeCompare(key)}>
                {item.instrument.identifier} x
              </button>
            );
          })}
        </div>

        {primary?.instrument.asset_type === "fixed_income" && (
          <div className="graph-search-mode">
            <button
              type="button"
              className={`bonds-chip${metric === "price" ? " active" : ""}`}
              onClick={() => setMetricWithReset("price")}
            >
              Price
            </button>
            <button
              type="button"
              className={`bonds-chip${metric === "yield" ? " active" : ""}`}
              onClick={() => setMetricWithReset("yield")}
              disabled={!canYield}
            >
              Yield
            </button>
          </div>
        )}

        <div className="graph-search-mode">
          <button
            type="button"
            className={`bonds-chip${chartStyle === "line" ? " active" : ""}`}
            onClick={() => setChartStyle("line")}
          >
            Linha
          </button>
          <button
            type="button"
            className={`bonds-chip${chartStyle === "area" ? " active" : ""}`}
            onClick={() => setChartStyle("area")}
          >
            Montanha
          </button>
          <button
            type="button"
            className={`bonds-chip${chartStyle === "candles" ? " active" : ""}`}
            onClick={() => setChartStyle("candles")}
            disabled={metric === "yield" || primary?.instrument.asset_type === "fixed_income"}
          >
            Candle
          </button>
        </div>

        {compare.length > 0 && (
          <div className="graph-search-mode">
            <button
              type="button"
              className={`bonds-chip${comparisonScale === "return_pct" ? " active" : ""}`}
              onClick={() => setComparisonScale("return_pct")}
            >
              Comparar % retorno
            </button>
            <button
              type="button"
              className={`bonds-chip${comparisonScale === "base100" ? " active" : ""}`}
              onClick={() => setComparisonScale("base100")}
            >
              Comparar base 100
            </button>
            <button
              type="button"
              className={`bonds-chip${comparisonScale === "absolute" ? " active" : ""}`}
              onClick={() => setComparisonScale("absolute")}
            >
              Valor absoluto
            </button>
          </div>
        )}

        <div className="graph-color-grid">
          {activeInstruments.map((item, idx) => {
            const key = instrumentKey(item.instrument);
            const lineColor = colorByInstrument[key] ?? DEFAULT_COLORS[idx % DEFAULT_COLORS.length];
            const fillColor = fillColorByInstrument[key] ?? DEFAULT_AREA_FILL_COLOR;
            return (
              <label key={key} className="graph-color-item">
                <span>{item.instrument.identifier}</span>
                <div className="graph-color-pair">
                  <small>Linha</small>
                  <input type="color" value={lineColor} onChange={(e) => updateSeriesColor(key, e.target.value)} />
                </div>
                {displayedChartStyle === "area" && (
                  <div className="graph-color-pair">
                    <small>Preench.</small>
                    <input type="color" value={fillColor} onChange={(e) => updateSeriesFillColor(key, e.target.value)} />
                  </div>
                )}
              </label>
            );
          })}
        </div>
      </div>

      {seriesError && <p className="error-text">{seriesError}</p>}

      <div className="card graph-chart-card">
        {seriesLoading && <p>Carregando series...</p>}
        {!seriesLoading && !primary && <p className="muted-text">Selecione um ativo para iniciar o grafico.</p>}
        {!seriesLoading && primary && chartSeries.length === 0 && <p className="muted-text">Sem dados para os filtros selecionados.</p>}

        <div className="graph-trading-wrap">
          <div className="graph-overlay-tools">
            <button type="button" className="graph-overlay-tool-btn" onClick={recenterChartView}>
              Recentrar
            </button>
          </div>
          <TradingLineChart
            key={chartRenderKey}
            series={chartSeries}
            height={chartHeight}
            focusToken={viewportToken}
            initialVisibleDays={365}
            chartStyle={displayedChartStyle}
            onVisibleRangeChange={handleVisibleRangeChange}
            onSelectionDragChange={handleSelectionDragChange}
          />
          {draggedRangePerf && (
            <div className="graph-drag-performance-pill">
              {`${new Date(draggedRangePerf.fromEpoch * 1000).toLocaleDateString()} → ${new Date(
                draggedRangePerf.toEpoch * 1000
              ).toLocaleDateString()} | `}
              {draggedRangePerf.performance === null
                ? "Sem dados suficientes"
                : `${draggedRangePerf.performance >= 0 ? "+" : ""}${draggedRangePerf.performance.toFixed(2)}%`}
            </div>
          )}

          <div className="graph-overlay-search" ref={suggestWrapRef}>
            <input
              className="text-input graph-overlay-input"
              value={searchInput}
              onChange={(e) => {
                setSearchInput(e.target.value);
                setSuggestOpen(true);
              }}
              onFocus={() => setSuggestOpen(true)}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown") {
                  if (suggestions.length === 0) return;
                  e.preventDefault();
                  setSuggestOpen(true);
                  setActiveIndex((prev) => (prev + 1 >= suggestions.length ? 0 : prev + 1));
                  return;
                }
                if (e.key === "ArrowUp") {
                  if (suggestions.length === 0) return;
                  e.preventDefault();
                  setSuggestOpen(true);
                  setActiveIndex((prev) => (prev <= 0 ? suggestions.length - 1 : prev - 1));
                  return;
                }
                if (e.key === "Escape") {
                  setSuggestOpen(false);
                  setActiveIndex(-1);
                  return;
                }
                if (e.key === "Enter") {
                  if (suggestions.length === 0) return;
                  e.preventDefault();
                  const idx = activeIndex >= 0 && activeIndex < suggestions.length ? activeIndex : 0;
                  applySelection(suggestions[idx]);
                }
              }}
              placeholder={searchMode === "primary" ? "Digite o ativo no grafico..." : "Adicionar comparativo..."}
            />
            {suggestOpen && (
              <div className="graph-search-menu graph-search-menu-overlay">
                {suggestLoading && <div className="graph-search-item muted-text">Buscando...</div>}
                {!suggestLoading && searchInput.trim().length >= 1 && suggestions.length === 0 && (
                  <div className="graph-search-item muted-text">Sem sugestoes.</div>
                )}
                {!suggestLoading &&
                  suggestions.map((item, idx) => (
                    <button
                      key={`${item.asset_type}-${item.identifier}-${item.bond_type ?? ""}`}
                      type="button"
                      className={`graph-search-item${activeIndex === idx ? " active" : ""}`}
                      onMouseDown={(ev) => ev.preventDefault()}
                      onMouseEnter={() => setActiveIndex(idx)}
                      onClick={() => applySelection(item)}
                    >
                      <span>{item.label}</span>
                      <small>
                        {item.source.toUpperCase()}
                        {item.delay_minutes ? ` | atraso ${item.delay_minutes}m` : ""}
                        {item.provider_type ? ` | ${item.provider_type}` : ""}
                      </small>
                    </button>
                  ))}
              </div>
            )}
          </div>
        </div>

        <button type="button" className="graph-height-handle" onMouseDown={startResize} aria-label="Ajustar altura" />

        {backfillLoading && <p className="muted-text">Carregando historico adicional...</p>}

        <div className="graph-last-price-grid">
          {lastPriceItems.map((item) => {
            const delta = item.last !== null && item.prev !== null ? item.last - item.prev : null;
            const pct = delta !== null && item.prev && item.prev !== 0 ? (delta / item.prev) * 100 : null;
            return (
              <div key={item.key} className={`graph-last-price-card${item.status !== "ok" ? " warn" : ""}`}>
                <div className="graph-last-price-title">
                  {item.name}
                  {activeMetric === "yield" ? " (Yield)" : ""}
                </div>
                <div className="graph-last-price-main">
                  {item.last !== null ? `${item.last.toFixed(4)}${activeMetric === "yield" ? "%" : ""}` : "-"}
                </div>
                <div className="graph-last-price-sub">
                  {delta !== null ? `${delta >= 0 ? "+" : ""}${delta.toFixed(4)}${activeMetric === "yield" ? " p.p." : ""}` : "-"}
                  {pct !== null && activeMetric !== "yield" ? ` (${pct >= 0 ? "+" : ""}${pct.toFixed(2)}%)` : ""}
                </div>
                <div className="graph-last-price-perf-grid">
                  <span>7D: {item.perfWeek === null ? "-" : `${item.perfWeek >= 0 ? "+" : ""}${item.perfWeek.toFixed(2)}%`}</span>
                  <span>1M: {item.perfMonth === null ? "-" : `${item.perfMonth >= 0 ? "+" : ""}${item.perfMonth.toFixed(2)}%`}</span>
                  <span>6M: {item.perfSemester === null ? "-" : `${item.perfSemester >= 0 ? "+" : ""}${item.perfSemester.toFixed(2)}%`}</span>
                  <span>1A: {item.perfYear === null ? "-" : `${item.perfYear >= 0 ? "+" : ""}${item.perfYear.toFixed(2)}%`}</span>
                </div>
                <small>
                  {item.source.toUpperCase()}
                  {item.feedUsed ? ` | ${item.feedUsed}` : ""}
                  {item.ts ? ` | ${new Date(item.ts).toLocaleString()}` : ""}
                </small>
              </div>
            );
          })}
        </div>
        <div className="graph-returns-wrap">
          <button type="button" className="graph-returns-btn" onClick={() => setShowMonthlyReturns((v) => !v)} disabled={!primarySeriesRow}>
            Retornos
          </button>
        </div>
        {showMonthlyReturns && (
          <div className="table-wrap graph-returns-table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Ano</th>
                  {MONTH_LABELS_PT.map((month) => (
                    <th key={`m-${month}`}>{month}</th>
                  ))}
                  <th>Ano</th>
                </tr>
              </thead>
              <tbody>
                {monthlyReturnMatrix.years.map((year) => (
                  <tr key={`y-${year}`}>
                    <td>{year}</td>
                    {MONTH_LABELS_PT.map((month) => {
                      const value = monthlyReturnMatrix.values.get(`${year}-${month}`) ?? null;
                      return <td key={`${year}-${month}`}>{value === null ? "-" : `${value >= 0 ? "+" : ""}${(value * 100).toFixed(2)}%`}</td>;
                    })}
                    <td>
                      {monthlyReturnMatrix.yearly.get(year) === null || monthlyReturnMatrix.yearly.get(year) === undefined
                        ? "-"
                        : `${(monthlyReturnMatrix.yearly.get(year) ?? 0) >= 0 ? "+" : ""}${((monthlyReturnMatrix.yearly.get(year) ?? 0) * 100).toFixed(2)}%`}
                    </td>
                  </tr>
                ))}
                {monthlyReturnMatrix.years.length === 0 && (
                  <tr>
                    <td colSpan={14} className="muted-text">
                      Sem dados para montar a grade de retornos.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {primary?.instrument.asset_type === "fixed_income" && (
        <aside className="card graph-detail-card">
          {detailLoading && <p>Carregando descritivo...</p>}
          {detailError && <p className="error-text">{detailError}</p>}
          {detail?.bond && (
            <div className="fixed-income-detail-grid">
              <div>
                <b>Issuer</b>
                <span>{detail.bond.issuer_name ?? "-"}</span>
              </div>
              <div>
                <b>Symbol</b>
                <span>{detail.bond.issue_symbol_identifier ?? "-"}</span>
              </div>
              <div>
                <b>CUSIP</b>
                <span>{detail.bond.cusip ?? "-"}</span>
              </div>
              <div>
                <b>Maturity</b>
                <span>{detail.bond.maturity_date ?? "-"}</span>
              </div>
              <div>
                <b>Coupon</b>
                <span>{detail.bond.coupon_rate?.toFixed(3) ?? "-"}%</span>
              </div>
              <div>
                <b>Yield</b>
                <span>{detail.bond.last_sale_yield?.toFixed(3) ?? "-"}%</span>
              </div>
              <div>
                <b>Price</b>
                <span>{detail.bond.last_sale_price?.toFixed(3) ?? "-"}</span>
              </div>
              <div>
                <b>Next Call Date</b>
                <span>{detail.bond.next_call_date ?? "-"}</span>
              </div>
            </div>
          )}
        </aside>
      )}
    </section>
  );
}
