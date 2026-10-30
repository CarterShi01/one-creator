import type { RouteSnapshot } from "@cockpit/frontend-core";
import { ChatSurface } from "./chat-surface";
import { AutomationSurface } from "./automation-surface";
import "./assistant-surface.css";

export function assistantHref(kind: "chat" | "automation", detail?: { key: string; value: string }, target?: string): string {
  const params = new URLSearchParams({ v: kind });
  if (detail?.value) params.set(detail.key, detail.value);
  if (target) params.set("assistant_target", target);
  return `/cockpit?${params.toString()}`;
}
export function M7AssistantSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  if (surfaceId === "automation.schedules") return <AutomationSurface route={route} onNavigate={onNavigate} />;
  return <ChatSurface route={route} onNavigate={onNavigate} />;
}
