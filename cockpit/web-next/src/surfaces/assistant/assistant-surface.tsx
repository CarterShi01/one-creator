import type { RouteSnapshot } from "@cockpit/frontend-core";
import { ProviderSurface } from "../agent/provider-surface";
import "./assistant-surface.css";

export function assistantHref(kind: "chat" | "automation", detail?: { key: string; value: string }, target?: string): string {
  const params = kind === "automation"
    ? new URLSearchParams({ v: "agent", agent_view: "automation", automation_view: "schedules" })
    : new URLSearchParams({ v: "chat" });
  if (detail?.value) params.set(detail.key, detail.value);
  if (target) params.set("assistant_target", target);
  return `/cockpit?${params.toString()}`;
}
export function M7AssistantSurface({ route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  return <ProviderSurface route={route} onNavigate={onNavigate} />;
}
