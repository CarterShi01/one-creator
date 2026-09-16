/** Browser-only state and URL validation for the external execution Provider. */
import { EXECUTION_FALLBACK, HANDOFF_TTL_MS, handoffMatches, readProviderHandoff, safeExecutionReturn } from "./provider-handoff";
const READY_KEY = "oc.omnigent.handoff-ready.v2";
const RETURN_KEY = "oc.omnigent.handoff-pending.v2";

function storageRead(key: string): string | null { try { return sessionStorage.getItem(key); } catch { return null; } }
function storageWrite(key: string, value: string): boolean { try { sessionStorage.setItem(key, value); return true; } catch { return false; } }
function storageRemove(key: string): void { try { sessionStorage.removeItem(key); } catch { /* Nothing remains to clear. */ } }

export function normalizeProviderOrigin(raw: unknown, production = import.meta.env.PROD, parentOrigin = window.location.origin): string | null {
  try {
    const selected = new URL(String(raw ?? "").trim());
    if (!(["http:", "https:"] as string[]).includes(selected.protocol)) return null;
    if (production && selected.protocol !== "https:") return null;
    if (selected.username || selected.password || selected.search || selected.hash || selected.pathname !== "/") return null;
    if (selected.origin === new URL(parentOrigin).origin) return null;
    return selected.toString();
  } catch { return null; }
}

export function providerSessionId(raw: unknown): string | null {
  const value = String(raw ?? "").trim().replace(/^omnigent-session:\/\//i, "").replace(/\/$/, "");
  return /^[A-Za-z0-9][A-Za-z0-9._~-]{0,255}$/.test(value) ? value : null;
}

export function providerSessionUrl(origin: string, raw: unknown): string {
  const id = providerSessionId(raw);
  return id ? new URL(`/__oc/workbench/c/${encodeURIComponent(id)}`, origin).toString() : origin;
}

export function providerSsoEnabled(): boolean { return import.meta.env.VITE_OMNIGENT_SSO_ENABLED === "1"; }
export function providerSsoReady(principalId: string, providerOrigin: string, now = Date.now()): boolean {
  if (!providerSsoEnabled()) return true;
  return handoffMatches(storageRead(READY_KEY), principalId, providerOrigin, now);
}
export function beginProviderSso(principalId: string, providerOrigin: string): boolean {
  if (!principalId || !normalizeProviderOrigin(providerOrigin)) return false;
  resetProviderSso();
  if (!storageWrite(RETURN_KEY, JSON.stringify({ principalId, providerOrigin, at: Date.now(),
    href: safeExecutionReturn(location.href, location.origin) }))) return false;
  location.replace(`${String(import.meta.env.VITE_API_BASE ?? "/api").replace(/\/$/, "")}/workbench/auth/start`);
  return true;
}
export function resetProviderSso(): void { storageRemove(READY_KEY); }
export function providerOidcResumeUrl(href: string, apiBase: string): string | null {
  const current = new URL(href);
  if (current.searchParams.get("oidc_resume") !== "1") return null;
  return `${apiBase.replace(/\/$/, "")}/oidc/resume`;
}
export function resumeProviderOidcAuthorization(): boolean {
  const target = providerOidcResumeUrl(location.href, String(import.meta.env.VITE_API_BASE ?? "/api"));
  if (!target) return false;
  location.replace(target); return true;
}
export function completeProviderSsoReturn(): boolean {
  if (!providerSsoEnabled()) return false;
  const current = new URL(location.href);
  if (current.searchParams.get("omnigent_auth") !== "complete") return false;
  const pending = readProviderHandoff(storageRead(RETURN_KEY), Date.now(), HANDOFF_TTL_MS);
  storageRemove(RETURN_KEY);
  const providerOrigin = normalizeProviderOrigin(import.meta.env.VITE_OMNIGENT_WORKBENCH_URL);
  const valid = pending && providerOrigin && pending.providerOrigin === providerOrigin;
  // A bare ?omnigent_auth=complete cannot invent a scoped readiness hint.
  if (valid) storageWrite(READY_KEY, JSON.stringify({ ...pending, at: Date.now() }));
  else resetProviderSso();
  const target = valid ? safeExecutionReturn(pending.href, location.origin) : EXECUTION_FALLBACK;
  location.replace(target); return true;
}
