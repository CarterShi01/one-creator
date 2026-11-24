import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClientProvider } from "@tanstack/react-query";
import "@/design/styles/framework.css";
import "@/design/styles/tokens.css";
import "@/design/styles/global.css";
import "@/design/styles/controls.css";
import { App, isDeviceSetupEntry } from "../App";
import { queryClient } from "@/query";
import { initializePlatformBridge } from "@/platform/runtime";
import { SurfaceErrorBoundary } from "@/app/workspace/SurfaceErrorBoundary";
import { initializeQueryPersistence } from "@/query/persistence";
import { QueryCacheStatus } from "@/app/chrome/QueryCacheStatus";
import { initializeResourceChanges } from "@/query/resource-changes";
import { initializeClientConnection } from "@/query/client-connection";
import { updateConnectionState } from "@/query/connection-state";
import { installAppearance } from "@/design/appearance";

// The palette goes on <html> before anything renders.
installAppearance();

const root = document.getElementById("root");

if (!root) throw new Error("Cockpit Next root element is missing");

const bridge = await initializePlatformBridge();
initializeClientConnection(bridge);
const deviceSetupEntry = isDeviceSetupEntry();
// Setup and machine-approval pages are disposable online entry points. They
// must never hydrate private Workspace data or let a background resource
// stream change the request epoch while the person is approving a machine.
if (!deviceSetupEntry) {
  await initializeQueryPersistence(queryClient, bridge.queryPersistence, window.location.origin);
  initializeResourceChanges(queryClient, bridge.resourceChanges);
}
if (!deviceSetupEntry && !/^\/m(?:\/|$)/.test(window.location.pathname)) {
  const { initializeCommands } = await import("@/app/workspace/commands");
  initializeCommands(queryClient, bridge);
}
if (import.meta.env.PROD && "serviceWorker" in navigator) {
  const register = () => {
    void navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {
      updateConnectionState({ actionError: "离线界面尚未安装成功，请联网刷新后重试。" });
    });
    const badge = navigator as Navigator & { clearAppBadge?: () => Promise<void> };
    if (typeof badge.clearAppBadge === "function") void badge.clearAppBadge().catch(() => {
      updateConnectionState({ actionError: "通知角标未能清除，请检查系统设置。" });
    });
  };
  if (document.readyState === "complete") register(); else window.addEventListener("load", register, { once: true });
}

createRoot(root).render(
  <StrictMode>
    <SurfaceErrorBoundary>
      <QueryCacheStatus />
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>
    </SurfaceErrorBoundary>
  </StrictMode>,
);
