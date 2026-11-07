import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClientProvider } from "@tanstack/react-query";
import "@/design/styles/framework.css";
import "@/design/styles/tokens.css";
import "@/design/styles/patternfly-theme.css";
import "@/design/styles/global.css";
import "@/floorplans/floorplans.css";
import "@/ui/patterns/patterns.css";
import "@/app/workspace/workspace-application.css";
import "../../home/home.css";
import "../../mobile-next/mobile-next.css";
import { App } from "../App";
import { queryClient } from "@/query";
import { completeProviderSsoReturn, resumeProviderOidcAuthorization } from "@/platform/provider-boundary";
import { initializePlatformBridge } from "@/platform/runtime";

const root = document.getElementById("root");

if (!root) throw new Error("Cockpit Next root element is missing");

await initializePlatformBridge();
if (import.meta.env.PROD && "serviceWorker" in navigator) window.addEventListener("load", () => {
  void navigator.serviceWorker.register("/sw.js", { scope: "/" });
  const badge = navigator as Navigator & { clearAppBadge?: () => Promise<void> };
  if (typeof badge.clearAppBadge === "function") void badge.clearAppBadge();
});

if (!resumeProviderOidcAuthorization() && !completeProviderSsoReturn()) createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
);
