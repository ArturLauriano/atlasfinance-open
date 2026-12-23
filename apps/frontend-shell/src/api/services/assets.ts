import { fetchJson } from "../http";
import type { AssetClassResponse, AssetSuggestion } from "../../types/contracts";

export function searchAssets(query: string, kind = "all", limit = 12): Promise<AssetSuggestion[]> {
  const qs = new URLSearchParams({
    q: query,
    kind,
    limit: String(limit)
  });
  return fetchJson<AssetSuggestion[]>(`/assets/search?${qs.toString()}`);
}

export function getAssetClass(identifier: string): Promise<AssetClassResponse> {
  const qs = new URLSearchParams({ identifier });
  return fetchJson<AssetClassResponse>(`/assets/classify?${qs.toString()}`);
}
