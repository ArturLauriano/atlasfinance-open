import { fetchJson } from "../http";
import type { ChartSearchResponse, ChartSeriesRequest, ChartSeriesResponse } from "../../types/contracts";

export function searchChartAssets(
  query: string,
  kind = "all",
  limit = 12,
  options?: { signal?: AbortSignal }
): Promise<ChartSearchResponse> {
  const qs = new URLSearchParams({
    q: query,
    kind,
    limit: String(limit)
  });
  return fetchJson<ChartSearchResponse>(`/chart/search?${qs.toString()}`, {
    signal: options?.signal
  });
}

export function getChartSeries(payload: ChartSeriesRequest, options?: { signal?: AbortSignal }): Promise<ChartSeriesResponse> {
  return fetchJson<ChartSeriesResponse>("/chart/series", {
    method: "POST",
    body: JSON.stringify(payload),
    signal: options?.signal
  });
}
