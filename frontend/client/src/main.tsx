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
import { queryClient } from "@frontend/workspace";
import { apiClient } from "@/query/api-client";
import { setAuthNavigator } from "@/platform/auth";
import { completeProviderSsoReturn, resumeProviderOidcAuthorization } from "@/platform/provider-boundary";
import { initializePlatformBridge } from "@/platform/runtime";
import { initializeWorkspacePresentation } from "@/platform/presentation";
import { CONNECTION_PATH, createDesktopPlatformBridge } from "./platform-bridge";
import { nativeFetch, nativeHost } from "./native";
import { DesktopApplication } from "./App";
import { ConnectionApplication } from "./connection/ConnectionApplication";

const root = document.getElementById("root");
if (!root) throw new Error("OC client root element is missing");

const host = nativeHost(window);
initializeWorkspacePresentation("desktop");

if (host) {
  // The interface is bundled locally; only data travels to the connected server,
  // sent by the main process with this device's credential attached.
  apiClient.configure({ baseUrl: "", fetch: nativeFetch(host) });
  setAuthNavigator({
    signIn: () => { window.location.assign(CONNECTION_PATH); },
    signOut: () => { void host.auth.signOut().finally(() => window.location.assign(CONNECTION_PATH)); },
  });
}

const path = window.location.pathname;
const onConnectionScreen = host !== null && (path === CONNECTION_PATH || path.startsWith(`${CONNECTION_PATH}/`));
if (!onConnectionScreen && ["/", "/cockpit/"].includes(path)) {
  window.history.replaceState(null, "", `/cockpit${window.location.search}${window.location.hash}`);
}
await initializePlatformBridge(window, createDesktopPlatformBridge(window, host));

if (onConnectionScreen && host) {
  createRoot(root).render(<StrictMode><ConnectionApplication host={host} /></StrictMode>);
} else if (!resumeProviderOidcAuthorization() && !completeProviderSsoReturn()) {
  createRoot(root).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <DesktopApplication />
      </QueryClientProvider>
    </StrictMode>,
  );
}
