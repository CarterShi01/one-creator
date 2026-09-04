/** Browser-only state and URL validation for the external execution Provider. */
const READY_KEY = "oc.m9.omnigent.ready-at";
const RETURN_KEY = "oc.m9.omnigent.return-to";
const READY_TTL_MS = 30 * 60_000;

function storageRead(key: string): string | null { try { return sessionStorage.getItem(key); } catch { return null; } }
function storageWrite(key: string, value: string): void { try { sessionStorage.setItem(key, value); } catch { /* Top-level handoff still works without storage. */ } }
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
  return id ? new URL(`/c/${encodeURIComponent(id)}`, origin).toString() : origin;
}

export function providerSsoEnabled(): boolean { return import.meta.env.VITE_OMNIGENT_SSO_ENABLED === "1"; }
export function providerSsoReady(now = Date.now()): boolean {
  if (!providerSsoEnabled()) return true;
  const readyAt = Number(storageRead(READY_KEY));
  return Number.isFinite(readyAt) && readyAt > 0 && now - readyAt < READY_TTL_MS;
}
export function beginProviderSso(): void {
  storageWrite(RETURN_KEY, `${location.pathname}${location.search}${location.hash}`);
  location.replace(`${String(import.meta.env.VITE_API_BASE ?? "/api").replace(/\/$/, "")}/workbench/auth/start`);
}
export function resetProviderSso(): void { storageRemove(READY_KEY); }
export function completeProviderSsoReturn(): boolean {
  if (!providerSsoEnabled()) return false;
  const current = new URL(location.href);
  if (current.searchParams.get("omnigent_auth") !== "complete") return false;
  storageWrite(READY_KEY, String(Date.now()));
  const fallback = "/?v=workbench&workbench=execution";
  const stored = storageRead(RETURN_KEY) ?? fallback;
  storageRemove(RETURN_KEY);
  let target = fallback;
  try {
    const selected = new URL(stored, location.origin);
    if (selected.origin === location.origin && selected.searchParams.get("v") === "workbench" && selected.searchParams.get("workbench") === "execution") target = `${selected.pathname}${selected.search}${selected.hash}`;
  } catch { /* Use fixed execution fallback. */ }
  location.replace(target); return true;
}
