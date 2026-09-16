import type { RouteSnapshot } from "@cockpit/frontend-core";
import { ChatSurface } from "./chat-surface";
import { AutomationSurface } from "./automation-surface";
import { InformationConnections } from "./information-connections";
import "./assistant-surface.css";

export function assistantHref(kind: "chat" | "automation" | "capabilities", detail?: { key: string; value: string }, target?: string): string {
  const params = new URLSearchParams({ v: "assistant" });
  if (kind !== "chat") params.set("assistant", kind);
  if (detail?.value) params.set(detail.key, detail.value);
  if (target) params.set("assistant_target", target);
  return `/?${params.toString()}`;
}
export function M7AssistantSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  if (surfaceId === "assistant.automation") return <AutomationSurface route={route} onNavigate={onNavigate} />;
  if (surfaceId === "assistant.capabilities") return <InformationConnections route={route} onNavigate={onNavigate} />;
  return <ChatSurface route={route} onNavigate={onNavigate} />;
}
