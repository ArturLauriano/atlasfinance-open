import { fetchJson } from "../http";
import type { FredSearchResponse, FredSeriesRequest, FredSeriesResponse } from "../../types/contracts";

export function searchFredSeries(
  query: string,
  limit = 12,
  options?: { signal?: AbortSignal }
): Promise<FredSearchResponse> {
  const qs = new URLSearchParams({
    q: query,
    limit: String(limit)
  });
  return fetchJson<FredSearchResponse>(`/fred/search?${qs.toString()}`, {
    signal: options?.signal
  });
}

export function getFredSeries(
  payload: FredSeriesRequest,
  options?: { signal?: AbortSignal }
): Promise<FredSeriesResponse> {
  return fetchJson<FredSeriesResponse>("/fred/series", {
    method: "POST",
    body: JSON.stringify(payload),
    signal: options?.signal
  });
}
