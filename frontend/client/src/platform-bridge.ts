import { createBrowserPlatformBridge, type PlatformBridge } from "@/platform";
import type { NativeHost } from "./native";

/** The client's connection screen, bundled with the Workspace in the same app. */
export const CONNECTION_PATH = "/connect";

/**
 * Platform bridge for the OC desktop client.
 *
 * Inside the Electron client every native action goes through `window.oc`.
 * Without a native host (development server, UI contract tests) it behaves like
 * the browser bridge with the desktop presentation.
 */
export function createDesktopPlatformBridge(target: Window = window, host: NativeHost | null = null): PlatformBridge {
  const browser = createBrowserPlatformBridge(target);
  return {
    ...browser,
    kind: "desktop",
    capabilities: { ...browser.capabilities, connectionSettings: host !== null, openPath: typeof host?.openPath === "function" },
    openExternal: async (url) => {
      if (host) await host.openExternal(url);
      else await browser.openExternal(url);
    },
    openAccount: async () => {
      if (host) await host.openAccount();
      else await browser.openAccount();
    },
    openPath: async (path) => {
      if (!host?.openPath) return false;
      try { return (await host.openPath(path)).opened; } catch { return false; }
    },
    openConnection: async () => {
      if (host) target.location.assign(CONNECTION_PATH);
    },
  };
}
