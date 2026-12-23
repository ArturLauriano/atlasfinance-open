import { fetchBlob, fetchJson } from "../http";
import type { SimulatorFtRunRequest, SimulatorFtRunResponse, SimulatorPdfExportRequest } from "../../types/contracts";

export function runSimulatorFt(payload: SimulatorFtRunRequest): Promise<SimulatorFtRunResponse> {
  return fetchJson<SimulatorFtRunResponse>("/simulator/run-ft", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export async function exportSimulatorPdf(payload: SimulatorPdfExportRequest): Promise<Blob> {
  return fetchBlob("/simulator/export-pdf", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify(payload)
  });
}
