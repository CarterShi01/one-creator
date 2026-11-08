import { canonicalizeRoute } from "@frontend/frontend-core";

/** Navigation hints only. Provider cookies/ACL remain the auth authority. */
export interface ProviderHandoff {
  principalId: string;
  providerOrigin: string;
  at: number;
  href: string;
}
export const HANDOFF_TTL_MS = 5 * 60_000;
export const READY_TTL_MS = 30 * 60_000;
export const EXECUTION_FALLBACK = "/cockpit?v=agent&agent_view=execution";

export function safeExecutionReturn(raw: string, origin: string): string {
  try {
    const url = new URL(raw, origin);
    if (url.origin === origin && !url.username && !url.password && url.pathname === "/cockpit") {
      const canonical = canonicalizeRoute(`${url.pathname}${url.search}${url.hash}`);
      if (canonical.snapshot.params.v === "agent" && canonical.snapshot.params.agent_view === "execution") return canonical.href;
    }
  } catch { /* Fixed internal fallback; never follow an external return. */ }
  return EXECUTION_FALLBACK;
}

export function readProviderHandoff(raw: string | null, now: number, ttl: number): ProviderHandoff | null {
  try {
    const row = JSON.parse(raw ?? "null") as Partial<ProviderHandoff> | null;
    if (!row || typeof row.principalId !== "string" || !row.principalId || row.principalId.length > 256
      || typeof row.providerOrigin !== "string" || typeof row.href !== "string"
      || typeof row.at !== "number" || !Number.isFinite(row.at) || now < row.at || now - row.at >= ttl) return null;
    return row as ProviderHandoff;
  } catch { return null; }
}

export function handoffMatches(raw: string | null, principalId: string, providerOrigin: string, now: number): boolean {
  const row = readProviderHandoff(raw, now, READY_TTL_MS);
  return Boolean(row && principalId && row.principalId === principalId && row.providerOrigin === providerOrigin);
}
