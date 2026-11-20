import { createBrowserPlatformBridge, type PlatformBridge } from "@/platform";
import type { NativeHost } from "./native";
import { navigateClient } from "./router";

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
    capabilities: { ...browser.capabilities, notifications: host ? !!host.desktop : browser.capabilities.notifications,
      updates: !!host?.desktop, globalShortcut: !!host?.desktop, fileDrop: host !== null,
      commands: !!host?.commands, windows: !!host?.windows, resourceChanges: host ? !!host.resourceChanges : browser.capabilities.resourceChanges, queryPersistence: host ? !!host.queryPersistence : browser.capabilities.queryPersistence, diagnostics: !!host?.diagnostics, connectionSettings: host !== null, openPath: typeof host?.openPath === "function" },
    desktop: host?.desktop ?? null,
    hosting: host?.hosting ?? null,
    observeFileDrop: (listener) => {
      if (!host) return () => {};
      const drag = (event: DragEvent) => { if (event.dataTransfer?.types.includes("Files")) event.preventDefault(); };
      const drop = (event: DragEvent) => {
        const files = [...event.dataTransfer?.files ?? []];
        if (!files.length) return;
        event.preventDefault();
        if ([...event.dataTransfer?.items ?? []].some((item) => item.webkitGetAsEntry?.()?.isDirectory)) {
          listener([]); return;
        }
        listener(files);
      };
      target.document.addEventListener("dragover", drag);
      target.document.addEventListener("drop", drop);
      return () => { target.document.removeEventListener("dragover", drag); target.document.removeEventListener("drop", drop); };
    },
    commands: host?.commands ?? null,
    queryPersistence: host ? host.queryPersistence ?? null : browser.queryPersistence,
    diagnostics: host?.diagnostics ?? null,
    resourceChanges: host ? host.resourceChanges ?? null : browser.resourceChanges,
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
    openConnection: async (options) => {
      if (host) navigateClient(options?.updates ? `${CONNECTION_PATH}?updates=1` : CONNECTION_PATH, target);
    },
    openWindow: async (href) => host?.windows ? (await host.windows.open(href)).opened : false,
    notify: async (input) => {
      if (!host) return browser.notify(input);
      if (!host.desktop) return false;
      if (input.title !== "OC" || input.body) throw new TypeError("客户端通知只显示通用提示；具体内容请在应用中查看。");
      return (await host.desktop.notify()).shown;
    },
  };
}
