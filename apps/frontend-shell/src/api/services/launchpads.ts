import { fetchJson } from "../http";
import type {
  LaunchpadCreateRequest,
  LaunchpadDuplicateRequest,
  LaunchpadListResponse,
  LaunchpadOperationResponse,
  LaunchpadSnapshot,
  LaunchpadUpdateRequest
} from "../../types/contracts";

export function getLaunchpads(): Promise<LaunchpadListResponse> {
  return fetchJson<LaunchpadListResponse>("/launchpads");
}

export function getLaunchpadById(id: string): Promise<LaunchpadSnapshot> {
  return fetchJson<LaunchpadSnapshot>(`/launchpads/${encodeURIComponent(id)}`);
}

export function createLaunchpad(payload: LaunchpadCreateRequest): Promise<LaunchpadSnapshot> {
  return fetchJson<LaunchpadSnapshot>("/launchpads", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function updateLaunchpad(id: string, payload: LaunchpadUpdateRequest): Promise<LaunchpadSnapshot> {
  return fetchJson<LaunchpadSnapshot>(`/launchpads/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(payload)
  });
}

export function duplicateLaunchpad(id: string, payload?: LaunchpadDuplicateRequest): Promise<LaunchpadSnapshot> {
  return fetchJson<LaunchpadSnapshot>(`/launchpads/${encodeURIComponent(id)}/duplicate`, {
    method: "POST",
    body: JSON.stringify(payload ?? {})
  });
}

export function deleteLaunchpad(id: string): Promise<LaunchpadOperationResponse> {
  return fetchJson<LaunchpadOperationResponse>(`/launchpads/${encodeURIComponent(id)}`, {
    method: "DELETE"
  });
}

export function setDefaultLaunchpad(id: string): Promise<LaunchpadSnapshot> {
  return fetchJson<LaunchpadSnapshot>(`/launchpads/${encodeURIComponent(id)}/set-default`, {
    method: "POST"
  });
}
