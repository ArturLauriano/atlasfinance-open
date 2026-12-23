import type { ChartSearchResponse, ChartSeriesRequest, ChartSeriesResponse } from "../types/contracts";

interface CacheEntry<T> {
  expiresAt: number;
  lastAccess: number;
  data: T;
}

const RECENT_SERIES_TTL_MS = 20_000;
const HISTORICAL_SERIES_TTL_MS = 5 * 60_000;
const SLOW_ASSET_RECENT_TTL_MS = 2 * 60_000;
const SLOW_ASSET_HISTORICAL_TTL_MS = 15 * 60_000;
const SEARCH_TTL_MS = 60_000;
const SERIES_MAX_ENTRIES = 120;
const SEARCH_MAX_ENTRIES = 240;

const seriesCache = new Map<string, CacheEntry<ChartSeriesResponse>>();
const seriesInflight = new Map<string, Promise<ChartSeriesResponse>>();
const searchCache = new Map<string, CacheEntry<ChartSearchResponse>>();
const searchInflight = new Map<string, Promise<ChartSearchResponse>>();

function cloneSeriesResponse(value: ChartSeriesResponse): ChartSeriesResponse {
  return {
    series: (value.series ?? []).map((row) => ({
      ...row,
      instrument: { ...row.instrument },
      points: (row.points ?? []).map((point) => ({ ...point })),
      monthly_returns: (row.monthly_returns ?? []).map((item) => ({ ...item })),
      annual_returns: (row.annual_returns ?? []).map((item) => ({ ...item }))
    }))
  };
}

function cloneSearchResponse(value: ChartSearchResponse): ChartSearchResponse {
  return {
    items: (value.items ?? []).map((item) => ({ ...item }))
  };
}

function evictLru<T>(map: Map<string, CacheEntry<T>>, maxEntries: number): void {
  if (map.size <= maxEntries) return;
  let oldestKey: string | null = null;
  let oldestAccess = Number.POSITIVE_INFINITY;
  for (const [key, entry] of map.entries()) {
    if (entry.lastAccess < oldestAccess) {
      oldestAccess = entry.lastAccess;
      oldestKey = key;
    }
  }
  if (oldestKey) {
    map.delete(oldestKey);
  }
}

function buildSeriesCacheKey(payload: ChartSeriesRequest): string {
  const instruments = (payload.instruments ?? [])
    .map(
      (item) =>
        `${item.asset_type}|${String(item.identifier || "")
          .trim()
          .toUpperCase()}|${String(item.bond_type ?? "")
          .trim()
          .toUpperCase()}|${String(item.source_hint ?? "")
          .trim()
          .toUpperCase()}`
    )
    .join(",");
  return [
    instruments,
    payload.metric,
    payload.range,
    payload.interval,
    payload.feed,
    payload.from_ts ?? "",
    payload.to_ts ?? ""
  ].join("|");
}

function isHistoricalWindow(payload: ChartSeriesRequest): boolean {
  const now = Date.now();
  const end = payload.to_ts ? Date.parse(payload.to_ts) : now;
  if (!Number.isFinite(end)) return false;
  return now - end > 24 * 60 * 60 * 1000;
}

function seriesTtlMs(payload: ChartSeriesRequest): number {
  const onlySlowAssets = (payload.instruments ?? []).every(
    (item) => item.asset_type === "funds" || item.asset_type === "fixed_income"
  );
  if (onlySlowAssets) {
    return isHistoricalWindow(payload) ? SLOW_ASSET_HISTORICAL_TTL_MS : SLOW_ASSET_RECENT_TTL_MS;
  }
  return isHistoricalWindow(payload) ? HISTORICAL_SERIES_TTL_MS : RECENT_SERIES_TTL_MS;
}

function buildSearchKey(query: string, kind: string, limit: number): string {
  return `${String(query || "").trim().toLowerCase()}|${String(kind || "all").trim().toLowerCase()}|${Math.max(1, Number(limit) || 1)}`;
}

export async function getCachedChartSeries(
  payload: ChartSeriesRequest,
  fetcher: (payload: ChartSeriesRequest, options?: { signal?: AbortSignal }) => Promise<ChartSeriesResponse>,
  options?: { signal?: AbortSignal }
): Promise<ChartSeriesResponse> {
  const now = Date.now();
  const key = buildSeriesCacheKey(payload);
  const cached = seriesCache.get(key);
  if (cached && cached.expiresAt > now) {
    cached.lastAccess = now;
    return cloneSeriesResponse(cached.data);
  }
  if (cached && cached.expiresAt <= now) {
    seriesCache.delete(key);
  }

  const inflight = seriesInflight.get(key);
  if (inflight) {
    const out = await inflight;
    return cloneSeriesResponse(out);
  }

  const request = fetcher(payload, options)
    .then((out) => {
      const safe = cloneSeriesResponse(out);
      seriesCache.set(key, {
        data: safe,
        expiresAt: Date.now() + seriesTtlMs(payload),
        lastAccess: Date.now()
      });
      evictLru(seriesCache, SERIES_MAX_ENTRIES);
      return safe;
    })
    .finally(() => {
      seriesInflight.delete(key);
    });

  seriesInflight.set(key, request);
  const out = await request;
  return cloneSeriesResponse(out);
}

export async function getCachedChartSuggestions(
  query: string,
  kind: string,
  limit: number,
  fetcher: (query: string, kind: string, limit: number, options?: { signal?: AbortSignal }) => Promise<ChartSearchResponse>,
  options?: { signal?: AbortSignal }
): Promise<ChartSearchResponse> {
  const now = Date.now();
  const key = buildSearchKey(query, kind, limit);
  const cached = searchCache.get(key);
  if (cached && cached.expiresAt > now) {
    cached.lastAccess = now;
    return cloneSearchResponse(cached.data);
  }
  if (cached && cached.expiresAt <= now) {
    searchCache.delete(key);
  }

  const inflight = searchInflight.get(key);
  if (inflight) {
    const out = await inflight;
    return cloneSearchResponse(out);
  }

  const request = fetcher(query, kind, limit, options)
    .then((out) => {
      const safe = cloneSearchResponse(out);
      searchCache.set(key, {
        data: safe,
        expiresAt: Date.now() + SEARCH_TTL_MS,
        lastAccess: Date.now()
      });
      evictLru(searchCache, SEARCH_MAX_ENTRIES);
      return safe;
    })
    .finally(() => {
      searchInflight.delete(key);
    });

  searchInflight.set(key, request);
  const out = await request;
  return cloneSearchResponse(out);
}
