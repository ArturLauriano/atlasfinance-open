import { fetchJson } from "../http";
import type {
  FixedIncomeBondDetailResponse,
  FixedIncomeBondHistoryResponse,
  FixedIncomeBondSearchItem,
  FixedIncomeBondsResponse,
  FixedIncomeBondType,
  FixedIncomeIssuerSuggestResponse
} from "../../types/contracts";

export interface FixedIncomeBondsQuery {
  bond_type: FixedIncomeBondType;
  page?: number;
  page_size?: number;
  q?: string;
  issuer_name?: string;
  issuer_names?: string[];
  issuer_exact?: boolean;
  sort?: string;
  sort_order?: "asc" | "desc";
  maturity_from?: string;
  maturity_to?: string;
  not_matured_only?: boolean;
  exclude_empty_price?: boolean;
  exclude_empty_yield?: boolean;
}

export function getFixedIncomeBonds(query: FixedIncomeBondsQuery): Promise<FixedIncomeBondsResponse> {
  const qs = new URLSearchParams({ bond_type: query.bond_type });
  if (query.page) qs.set("page", String(query.page));
  if (query.page_size) qs.set("page_size", String(query.page_size));
  if (query.q) qs.set("q", query.q);
  if (query.issuer_name) qs.set("issuer_name", query.issuer_name);
  for (const issuer of query.issuer_names ?? []) {
    const text = String(issuer || "").trim();
    if (!text) continue;
    qs.append("issuer_names", text);
  }
  if (query.issuer_exact) qs.set("issuer_exact", "true");
  if (query.sort) qs.set("sort", query.sort);
  if (query.sort_order) qs.set("sort_order", query.sort_order);
  if (query.maturity_from) qs.set("maturity_from", query.maturity_from);
  if (query.maturity_to) qs.set("maturity_to", query.maturity_to);
  if (query.not_matured_only) qs.set("not_matured_only", "true");
  if (query.exclude_empty_price) qs.set("exclude_empty_price", "true");
  if (query.exclude_empty_yield) qs.set("exclude_empty_yield", "true");
  return fetchJson<FixedIncomeBondsResponse>(`/fixed-income/bonds?${qs.toString()}`);
}

export function suggestFixedIncomeIssuers(
  q: string,
  options?: { bond_type?: FixedIncomeBondType; limit?: number }
): Promise<FixedIncomeIssuerSuggestResponse> {
  const qs = new URLSearchParams({ q });
  if (options?.bond_type) qs.set("bond_type", options.bond_type);
  if (options?.limit) qs.set("limit", String(options.limit));
  return fetchJson<FixedIncomeIssuerSuggestResponse>(`/fixed-income/issuers/suggest?${qs.toString()}`);
}

export function searchFixedIncomeBonds(
  q: string,
  options?: { bond_type?: FixedIncomeBondType; limit?: number }
): Promise<FixedIncomeBondSearchItem[]> {
  const qs = new URLSearchParams({ q });
  if (options?.bond_type) qs.set("bond_type", options.bond_type);
  if (options?.limit) qs.set("limit", String(options.limit));
  return fetchJson<FixedIncomeBondSearchItem[]>(`/fixed-income/bonds/search?${qs.toString()}`);
}

export function getFixedIncomeBondDetail(
  bondType: FixedIncomeBondType,
  identifier: string
): Promise<FixedIncomeBondDetailResponse> {
  return fetchJson<FixedIncomeBondDetailResponse>(
    `/fixed-income/bonds/${encodeURIComponent(bondType)}/${encodeURIComponent(identifier)}`
  );
}

export function getFixedIncomeBondHistory(
  bondType: FixedIncomeBondType,
  identifier: string,
  options?: { from?: string; to?: string }
): Promise<FixedIncomeBondHistoryResponse> {
  const qs = new URLSearchParams();
  if (options?.from) qs.set("from", options.from);
  if (options?.to) qs.set("to", options.to);
  const suffix = qs.size > 0 ? `?${qs.toString()}` : "";
  return fetchJson<FixedIncomeBondHistoryResponse>(
    `/fixed-income/bonds/${encodeURIComponent(bondType)}/${encodeURIComponent(identifier)}/history${suffix}`
  );
}
