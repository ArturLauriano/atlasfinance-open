import { fetchJson } from "../http";
import type { HelpFaqResponse } from "../../types/contracts";

export function getHelpFaq(): Promise<HelpFaqResponse> {
  return fetchJson<HelpFaqResponse>("/help/faq");
}
