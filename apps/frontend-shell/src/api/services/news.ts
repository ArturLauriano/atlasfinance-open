import { fetchJson } from "../http";
import type { NewsItem, NewsLeadPreview } from "../../types/contracts";

export function getNews(limit = 40): Promise<NewsItem[]> {
  return fetchJson<NewsItem[]>(`/news/headlines?limit=${limit}`);
}

export function getNewsLead(url: string): Promise<NewsLeadPreview> {
  const qs = new URLSearchParams({ url });
  return fetchJson<NewsLeadPreview>(`/news/lead?${qs.toString()}`);
}
