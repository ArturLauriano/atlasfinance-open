import { fetchJson } from "../http";
import type { ComparatorFtRequest, ComparatorFtRunResponse } from "../../types/contracts";

export function runComparatorFt(payload: ComparatorFtRequest): Promise<ComparatorFtRunResponse> {
  return fetchJson<ComparatorFtRunResponse>("/comparator/run-ft", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}
