import { recordDiagnostic } from "../../platform/diagnostics";

export interface KeyValueStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

export function browserStorage(): KeyValueStorage | null {
  if (typeof window === "undefined") return null;
  try {
    const probe = "cockpit-next:storage-probe";
    window.localStorage.setItem(probe, probe);
    window.localStorage.removeItem(probe);
    return window.localStorage;
  } catch {
    return null;
  }
}

export function clearPrivateViewStorage(): void {
  if (typeof window === "undefined") return;
  try {
    const storage = window.sessionStorage;
    const keys: string[] = [];
    for (let index = 0; index < storage.length; index += 1) {
      const key = storage.key(index);
      if (key?.startsWith("cockpit-next:") && /:(?:recent|workspace-ui):v\d+$/.test(key)) keys.push(key);
    }
    for (const key of keys) storage.removeItem(key);
  } catch {
    recordDiagnostic("error", { event: "window-state-error", error: "Error" }, null);
    console.warn("OC private view storage cleanup unavailable");
  }
}
