import { fetchJson } from "../http";
import type { PortfolioRenameRequest, PortfolioSaveRequest, PortfolioSummary } from "../../types/contracts";

export function listPortfolios(): Promise<PortfolioSummary[]> {
  return fetchJson<PortfolioSummary[]>("/portfolios");
}

export function getPortfolio(name: string): Promise<PortfolioSaveRequest> {
  return fetchJson<PortfolioSaveRequest>(`/portfolios/${encodeURIComponent(name)}`);
}

export function savePortfolio(payload: PortfolioSaveRequest): Promise<{ ok: boolean }> {
  return fetchJson<{ ok: boolean }>("/portfolios", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function renamePortfolio(name: string, newName: string): Promise<{ ok: boolean }> {
  const payload: PortfolioRenameRequest = { new_name: newName };
  return fetchJson<{ ok: boolean }>(`/portfolios/${encodeURIComponent(name)}`, {
    method: "PUT",
    body: JSON.stringify(payload)
  });
}

export function deletePortfolio(name: string): Promise<{ ok: boolean }> {
  return fetchJson<{ ok: boolean }>(`/portfolios/${encodeURIComponent(name)}`, {
    method: "DELETE"
  });
}
