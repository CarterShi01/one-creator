import { useEffect, type ReactNode } from "react";
import { getPlatformBridge } from "@/platform/runtime";
import { navigateWorkspace } from "@/app/workspace/workspace-route";

export type AppSettingsTab = "general" | "appearance" | "updates" | "diagnostics";

/** 应用设置 (bottom left, Mod+,): settings of this application on this computer. */
export const APP_SETTINGS_HREF = "/cockpit?v=settings";
/** 连接 (from the host mark at the top left): this computer's connection to its host. */
export const CONNECTION_HREF = "/cockpit?v=connection";

function open(href: string): void {
  if (["/", "/cockpit", "/cockpit/"].includes(window.location.pathname)) navigateWorkspace(href, true);
  else window.location.assign(href);
}

export function openAppSettings(tab?: AppSettingsTab): void {
  open(tab ? `${APP_SETTINGS_HREF}&settings_view=${tab}` : APP_SETTINGS_HREF);
}

export function openConnectionPage(): void {
  open(CONNECTION_HREF);
}

/** The native menu's 诊断 opens 应用设置 › 诊断; there is no separate diagnostics window. */
export function DiagnosticsRequests({ children }: { readonly children: ReactNode }) {
  useEffect(() => getPlatformBridge().diagnostics?.onOpen?.(() => openAppSettings("diagnostics")), []);
  return <>{children}</>;
}
