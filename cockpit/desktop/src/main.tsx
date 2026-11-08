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
import { queryClient } from "@cockpit/workspace";
import { completeProviderSsoReturn, resumeProviderOidcAuthorization } from "@/platform/provider-boundary";
import { initializePlatformBridge } from "@/platform/runtime";
import { initializeWorkspacePresentation } from "@/platform/presentation";
import { createDesktopPlatformBridge } from "./platform-bridge";
import { DesktopApplication } from "./App";

const root = document.getElementById("root");
if (!root) throw new Error("Cockpit Desktop root element is missing");

initializeWorkspacePresentation("desktop");
if (["/", "/cockpit/"].includes(window.location.pathname)) {
  window.history.replaceState(null, "", `/cockpit${window.location.search}${window.location.hash}`);
}
await initializePlatformBridge(window, createDesktopPlatformBridge(window));
if (!resumeProviderOidcAuthorization() && !completeProviderSsoReturn()) createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <DesktopApplication />
    </QueryClientProvider>
  </StrictMode>,
);
