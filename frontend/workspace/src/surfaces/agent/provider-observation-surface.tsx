import type { RouteSnapshot } from "@frontend/frontend-core";
import { ProviderSurface } from "./provider-surface";

/** Agent › 外部 Agent, optionally with an OC context to reference (`provider_target`). */
export function providerObservationHref(target?: string): string {
  const params = new URLSearchParams({ v: "agent", agent_view: "providers" });
  if (target) params.set("provider_target", target);
  return `/cockpit?${params.toString()}`;
}

export function automationHref(detail?: { key: string; value: string }): string {
  const params = new URLSearchParams({ v: "automation", automation_view: "schedules" });
  if (detail?.value) params.set(detail.key, detail.value);
  return `/cockpit?${params.toString()}`;
}

export function ProviderObservationSurface({ route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  return <ProviderSurface route={route} onNavigate={onNavigate} />;
}
