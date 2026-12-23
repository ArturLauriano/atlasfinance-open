import { useEffect, useRef } from "react";

import type { PanelLaunchpadSnapshot, PanelSaveStatus } from "./types";
import { panelDraftStorageKey } from "./types";

export function readLocalLaunchpadDraft(launchpadId: string): PanelLaunchpadSnapshot | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(panelDraftStorageKey(launchpadId));
    if (!raw) return null;
    return JSON.parse(raw) as PanelLaunchpadSnapshot;
  } catch {
    return null;
  }
}

export function writeLocalLaunchpadDraft(snapshot: PanelLaunchpadSnapshot): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(panelDraftStorageKey(snapshot.id), JSON.stringify(snapshot));
  } catch {
    // ignore quota/storage errors
  }
}

export function clearLocalLaunchpadDraft(launchpadId: string): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(panelDraftStorageKey(launchpadId));
  } catch {
    // ignore
  }
}

interface UsePanelAutosaveOptions {
  draft: PanelLaunchpadSnapshot | null;
  saveStatus: PanelSaveStatus;
  autosaveEnabled?: boolean;
  delayMs?: number;
  onAutosave: () => Promise<void> | void;
}

export function usePanelAutosave({
  draft,
  saveStatus,
  autosaveEnabled = true,
  delayMs = 700,
  onAutosave
}: UsePanelAutosaveOptions): void {
  const timerRef = useRef<number | null>(null);
  const autosaveRef = useRef(onAutosave);
  autosaveRef.current = onAutosave;

  useEffect(() => {
    if (!draft) return;
    writeLocalLaunchpadDraft(draft);
  }, [draft]);

  useEffect(() => {
    if (!autosaveEnabled || !draft) return;
    if (saveStatus !== "dirty") return;
    if (timerRef.current) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    timerRef.current = window.setTimeout(() => {
      timerRef.current = null;
      void autosaveRef.current();
    }, delayMs);
    return () => {
      if (timerRef.current) {
        window.clearTimeout(timerRef.current);
        timerRef.current = null;
      }
    };
  }, [autosaveEnabled, delayMs, draft, saveStatus]);
}

