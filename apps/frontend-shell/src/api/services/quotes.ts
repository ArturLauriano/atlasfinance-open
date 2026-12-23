import { fetchJson } from "../http";
import type {
  BondCurvesResponse,
  BondYieldTableResponse,
  CommoditiesResponse,
  MarketMoverSetOption,
  MarketMoversResponse,
  QuotesResponse
} from "../../types/contracts";

export function getQuotes(region: string): Promise<QuotesResponse> {
  return fetchJson<QuotesResponse>(`/quotes/indices?region=${encodeURIComponent(region)}`);
}

export function getCommodities(): Promise<CommoditiesResponse> {
  return fetchJson<CommoditiesResponse>("/quotes/commodities");
}

export function getMarketMoverSets(): Promise<MarketMoverSetOption[]> {
  return fetchJson<MarketMoverSetOption[]>("/quotes/market-movers/sets");
}

export function getMarketMovers(rankingSet: string): Promise<MarketMoversResponse> {
  const qs = new URLSearchParams({ ranking_set: rankingSet });
  return fetchJson<MarketMoversResponse>(`/quotes/market-movers?${qs.toString()}`);
}

export function getBondCurves(regions: string[]): Promise<BondCurvesResponse> {
  const qs = new URLSearchParams();
  for (const region of regions) {
    qs.append("regions", region);
  }
  return fetchJson<BondCurvesResponse>(`/quotes/bonds/curves?${qs.toString()}`);
}

export function getBondYieldTable(region: string): Promise<BondYieldTableResponse> {
  const qs = new URLSearchParams({ region });
  return fetchJson<BondYieldTableResponse>(`/quotes/bonds/table?${qs.toString()}`);
}
