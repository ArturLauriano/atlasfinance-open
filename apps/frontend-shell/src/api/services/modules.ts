import { fetchJson } from "../http";
import type { ModuleDescriptor } from "../../types/contracts";

export function getModules(): Promise<ModuleDescriptor[]> {
  return fetchJson<ModuleDescriptor[]>("/modules");
}
