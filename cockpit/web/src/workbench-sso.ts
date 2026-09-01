/** Browser-only state for the automatic top-level Omnigent OIDC handoff. */

const READY_KEY = "oc:workbench-sso:ready-at";
const RETURN_KEY = "oc:workbench-sso:return-to";
const IN_FLIGHT_KEY = "oc:workbench-sso:in-flight";
const READY_TTL_MS = 30 * 60_000;

export function workbenchSsoEnabled(): boolean {
  return import.meta.env.VITE_OMNIGENT_SSO_ENABLED === "1";
}

function readSession(key: string): string | null {
  try {
    return window.sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeSession(key: string, value: string): void {
  try {
    window.sessionStorage.setItem(key, value);
  } catch {
    // Top-level navigation still works; storage denial only loses deep-link recovery.
  }
}

function removeSession(key: string): void {
  try {
    window.sessionStorage.removeItem(key);
  } catch {
    // A denied storage API has nothing to clear.
  }
}

export function hasFreshWorkbenchSso(now = Date.now()): boolean {
  if (!workbenchSsoEnabled()) return true;
  const readyAt = Number(readSession(READY_KEY));
  return Number.isFinite(readyAt) && readyAt > 0 && now - readyAt < READY_TTL_MS;
}

export function beginWorkbenchSso(): void {
  const current = `${window.location.pathname}${window.location.search}${window.location.hash}`;
  writeSession(RETURN_KEY, current);
  writeSession(IN_FLIGHT_KEY, String(Date.now()));
  const apiBase = String(import.meta.env.VITE_OC_API_BASE ?? "").replace(/\/$/, "");
  window.location.replace(`${apiBase}/api/workbench/auth/start`);
}

export function resetWorkbenchSso(): void {
  removeSession(READY_KEY);
  removeSession(IN_FLIGHT_KEY);
}

export function completeWorkbenchSsoReturn(): boolean {
  if (!workbenchSsoEnabled()) return false;
  const current = new URL(window.location.href);
  if (current.searchParams.get("omnigent_auth") !== "complete") return false;

  writeSession(READY_KEY, String(Date.now()));
  removeSession(IN_FLIGHT_KEY);
  const fallback = "/?v=workbench&workbench=execution";
  const stored = readSession(RETURN_KEY) ?? fallback;
  removeSession(RETURN_KEY);

  let target = fallback;
  try {
    const selected = new URL(stored, window.location.origin);
    if (selected.origin === window.location.origin
      && selected.searchParams.get("v") === "workbench"
      && selected.searchParams.get("workbench") === "execution") {
      target = `${selected.pathname}${selected.search}${selected.hash}`;
    }
  } catch {
    // The fixed execution route is the safe recovery target.
  }
  window.location.replace(target);
  return true;
}

export function shouldResumeOidcAuthorization(): boolean {
  return new URL(window.location.href).searchParams.get("oidc_resume") === "1";
}

export function resumeOidcAuthorization(): void {
  const apiBase = String(import.meta.env.VITE_OC_API_BASE ?? "").replace(/\/$/, "");
  window.location.replace(`${apiBase}/api/oidc/resume`);
}

export function workbenchLogoutUrl(baseUrl: string | null): string | null {
  if (!workbenchSsoEnabled() || !baseUrl) return null;
  return new URL("/auth/logout", baseUrl).toString();
}
