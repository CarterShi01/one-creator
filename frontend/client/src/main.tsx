import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClientProvider } from "@tanstack/react-query";
import "@/design/styles/framework.css";
import "@/design/styles/tokens.css";
import "@/design/styles/global.css";
import "@/design/styles/controls.css";
import "@/floorplans/floorplans.css";
import "@/ui/patterns/patterns.css";
import "@/app/workspace/workspace-application.css";
import { queryClient } from "@frontend/workspace";
import { apiClient } from "@/query/api-client";
import { setAuthNavigator } from "@/platform/auth";
import { initializePlatformBridge } from "@/platform/runtime";
import { initializeWorkspacePresentation } from "@/platform/presentation";
import { CONNECTION_PATH, createDesktopPlatformBridge } from "./platform-bridge";
import { nativeFetch, nativeHost, operationHost } from "./native";
import { ClientApplication } from "./App";
import { DiagnosticsRequests } from "@/app/chrome/app-pages";
import { flushQueryPersistence, initializeQueryPersistence } from "@/query/persistence";
import { updateConnectionState } from "@/query/connection-state";
import { initializeResourceChanges } from "@/query/resource-changes";
import { navigateClient } from "./router";
import { initializeCommands } from "@/app/workspace/commands";
import { initializeClientConnection } from "@/query/client-connection";
import { installAppearance, observeTheme } from "@/design/appearance";

// The palette goes on <html> before anything renders.
installAppearance();

const root = document.getElementById("root");
if (!root) throw new Error("OC client root element is missing");

const host = nativeHost(window);
initializeWorkspacePresentation("desktop");
if (host?.platform === "darwin" && host.windowState) {
  // In full screen macOS shows no window buttons, so nothing has to keep clear of them.
  const apply = (state: { readonly fullScreen: boolean }) => {
    document.documentElement.toggleAttribute("data-oc-fullscreen", state.fullScreen === true);
  };
  host.windowState.observe(apply);
  void host.windowState.read().then(apply, () => undefined);
}

if (host?.windowState?.setColors) {
  // The window behind the page and the Windows window-button strip wear the palette too.
  const setColors = host.windowState.setColors.bind(host.windowState);
  const send = () => {
    const css = getComputedStyle(document.documentElement);
    const token = (name: string) => css.getPropertyValue(`--oc-color-${name}`).trim();
    void setColors({ background: token("canvas"), header: token("instrument"), symbol: token("graphite") }).catch(() => undefined);
  };
  send();
  observeTheme(send);
}

if (host) {
  // The interface is bundled locally; only data travels to the connected server,
  // sent by the main process with this device's credential attached.
  apiClient.configure({ baseUrl: "", fetch: nativeFetch(host) });
  setAuthNavigator({
    signIn: () => { navigateClient(CONNECTION_PATH); },
    signOut: () => {
      const connection = operationHost(host);
      void connection.auth.signOut().then((state) => {
        if (state.phase === "signed_out") navigateClient(CONNECTION_PATH);
        else updateConnectionState({ actionError: "退出期间账号已改变，当前登录未被更改。" });
      }, () => updateConnectionState({ actionError: "退出没有完成，请检查当前账号后重试。" }));
    },
  });
}

const path = window.location.pathname;
const onConnectionScreen = host !== null && (path === CONNECTION_PATH || path.startsWith(`${CONNECTION_PATH}/`));
if (!onConnectionScreen && ["/", "/cockpit/"].includes(path)) {
  window.history.replaceState(null, "", `/cockpit${window.location.search}${window.location.hash}`);
}
const bridge = await initializePlatformBridge(window, createDesktopPlatformBridge(window, host));
initializeClientConnection(bridge);
await initializeQueryPersistence(queryClient, bridge.queryPersistence, host ? null : window.location.origin);
initializeResourceChanges(queryClient, bridge.resourceChanges);
initializeCommands(queryClient, bridge);
if (host) {
  host.onNavigate?.((href) => navigateClient(href));
  let check = 0;
  // `reset` withdraws compatibility while a different server is being checked.
  // A re-check of the same server keeps it: withdrawing it would drop the
  // resource stream and refetch every query on each periodic status report.
  const checkCompatibility = async (reset: boolean) => {
    const current = ++check;
    if (reset) updateConnectionState({ compatible: false, compatibilityError: null });
    try {
      const state = await host.server.compatibility();
      if (current !== check) return;
      const unsupported = ["unknown_server", "unsupported_api_contract"].includes(state.reason ?? "");
      updateConnectionState({
        compatible: state.compatible,
        compatibilityError: unsupported ? "这个服务端版本暂不兼容，请更新客户端或检查连接。" : null,
      });
      if (state.compatible) await flushQueryPersistence();
    } catch { if (current === check) updateConnectionState({ compatible: false }); }
  };
  // The host reports its connection state every 30 seconds. Only a change of
  // server needs a new compatibility check.
  let checkedEndpoint: string | null = null;
  host.server.onState((state) => {
    if (!state.endpoint) {
      if (checkedEndpoint !== null) { check++; updateConnectionState({ compatible: false, compatibilityError: null }); }
      checkedEndpoint = null;
      return;
    }
    if (state.endpoint === checkedEndpoint) return;
    const previous = checkedEndpoint;
    checkedEndpoint = state.endpoint;
    void checkCompatibility(previous !== null);
  });
  host.auth.onChange(() => window.dispatchEvent(new Event("cockpit-authentication-required")));
  window.addEventListener("online", () => { void checkCompatibility(false); });
  window.addEventListener("cockpit-platform-resume", () => { void checkCompatibility(false); });
  if (!onConnectionScreen) void checkCompatibility(true);
}

createRoot(root).render(
  <StrictMode>
    <DiagnosticsRequests>
      <QueryClientProvider client={queryClient}>
        <ClientApplication host={host} />
      </QueryClientProvider>
    </DiagnosticsRequests>
  </StrictMode>,
);
