import { fetchJson } from "../http";
import type { CommandExecuteResponse, CommandSuggestResponse } from "../../types/contracts";

export function executeCommand(text: string): Promise<CommandExecuteResponse> {
  return fetchJson<CommandExecuteResponse>("/commands/execute", {
    method: "POST",
    body: JSON.stringify({ text })
  });
}

export function getCommandSuggestions(
  q: string,
  limit = 8,
  options?: { signal?: AbortSignal }
): Promise<CommandSuggestResponse> {
  const qs = new URLSearchParams({
    q,
    limit: String(limit)
  });
  return fetchJson<CommandSuggestResponse>(`/commands/suggest?${qs.toString()}`, {
    signal: options?.signal
  });
}
