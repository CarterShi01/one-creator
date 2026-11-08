import { canonicalizeRoute } from "@frontend/frontend-core";
import type { MobilePendingContext } from "./mobile-context";

export interface MobileCompatibilityReturn {
  readonly schema: "oc.mobile-compat-return/1";
  readonly principalScope: string;
  readonly returnHref: "/m/chat";
  readonly sourceHref: "/m" | "/m/chat" | "/m/work";
  readonly targetHref: string;
  readonly context: MobilePendingContext | null;
  readonly createdAt: string;
  readonly expiresAt: string;
}

type PendingInput = Omit<MobilePendingContext, "schema" | "attachedAt">;

const KEY = "oc.mobile-next.compat-return";
const MAX_AGE_MS = 2 * 60 * 60 * 1000;

function safeTarget(value: string): string | null {
  if (!value.startsWith("/") || value.startsWith("//") || Array.from(value).some((character) => character.charCodeAt(0) < 32)) return null;
  try { return canonicalizeRoute(value).href; } catch { return null; }
}

export function prepareCompatibilityReturn(scope: string, context: PendingInput | MobilePendingContext | null, target: string, source: MobileCompatibilityReturn["sourceHref"]): string | null {
  const targetHref = safeTarget(target); if (!targetHref) return null;
  const now = new Date(); const expires = new Date(now.valueOf() + MAX_AGE_MS);
  const sealedContext = context ? { ...context, schema: "oc.mobile-pending-context/1" as const, attachedAt: "attachedAt" in context ? context.attachedAt : now.toISOString() } : null;
  const value: MobileCompatibilityReturn = { schema: "oc.mobile-compat-return/1", principalScope: scope, returnHref: "/m/chat", sourceHref: source, targetHref, context: sealedContext, createdAt: now.toISOString(), expiresAt: expires.toISOString() };
  try {
    sessionStorage.setItem(KEY, JSON.stringify(value));
    if (sealedContext) sessionStorage.setItem(`oc.mobile-next.context.${scope}`, JSON.stringify(sealedContext));
  } catch { /* Browser Back remains the safe fallback. */ }
  return targetHref;
}

export function readCompatibilityReturn(scope: string): MobileCompatibilityReturn | null {
  try {
    const value = JSON.parse(sessionStorage.getItem(KEY) ?? "null") as Partial<MobileCompatibilityReturn> | null;
    if (!value || value.schema !== "oc.mobile-compat-return/1" || value.principalScope !== scope || value.returnHref !== "/m/chat" || typeof value.targetHref !== "string" || typeof value.expiresAt !== "string") return null;
    if (Date.parse(value.expiresAt) < Date.now() || safeTarget(value.targetHref) !== value.targetHref) { sessionStorage.removeItem(KEY); return null; }
    return value as MobileCompatibilityReturn;
  } catch { return null; }
}

export function clearCompatibilityReturn(): void { try { sessionStorage.removeItem(KEY); } catch { /* ignored */ } }
