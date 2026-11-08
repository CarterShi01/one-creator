import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

export type MobileContextKind = "message" | "task" | "project" | "session";

export interface MobilePendingContext {
  readonly schema: "oc.mobile-pending-context/1";
  readonly ref: string;
  readonly kind: MobileContextKind;
  readonly label: string;
  readonly legacyHref?: string;
  readonly attachedAt: string;
}

interface MobileContextValue {
  readonly scope: string;
  readonly pending: MobilePendingContext | null;
  readonly setPending: (next: Omit<MobilePendingContext, "schema" | "attachedAt">) => void;
  readonly clearPending: () => void;
}

const MobileContext = createContext<MobileContextValue | null>(null);

function storageKey(scope: string): string { return `oc.mobile-next.context.${scope}`; }

function read(scope: string): MobilePendingContext | null {
  try {
    const value = JSON.parse(sessionStorage.getItem(storageKey(scope)) ?? "null") as Partial<MobilePendingContext> | null;
    if (!value || value.schema !== "oc.mobile-pending-context/1" || typeof value.ref !== "string" || typeof value.label !== "string") return null;
    if (!["message", "task", "project", "session"].includes(String(value.kind))) return null;
    return value as MobilePendingContext;
  } catch { return null; }
}

export function MobileContextProvider({ scope, children }: { readonly scope: string; readonly children: ReactNode }) {
  const [pending, setState] = useState<MobilePendingContext | null>(() => read(scope));
  useEffect(() => { setState(read(scope)); }, [scope]);
  const value = useMemo<MobileContextValue>(() => ({
    scope,
    pending,
    setPending: (next) => setState({ ...next, schema: "oc.mobile-pending-context/1", attachedAt: new Date().toISOString() }),
    clearPending: () => setState(null),
  }), [pending, scope]);
  useEffect(() => {
    try {
      if (pending) sessionStorage.setItem(storageKey(scope), JSON.stringify(pending));
      else sessionStorage.removeItem(storageKey(scope));
    } catch { /* Context is a convenience; storage denial must not block chat. */ }
  }, [pending, scope]);
  return <MobileContext.Provider value={value}>{children}</MobileContext.Provider>;
}

export function useMobileContext(): MobileContextValue {
  const value = useContext(MobileContext);
  if (!value) throw new Error("MobileContextProvider is missing");
  return value;
}
