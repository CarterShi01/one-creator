import { serverInfoApi, safeOrigin } from "../query/server-info.api";
import { ACCOUNT_HOME_PATH } from "./product-entry";
import type { NetworkState, PickedFile, PlatformBridge, SafeAreaInsets, SaveFileInput, ShareInput } from "./contract";
import { createBrowserQueryPersistence } from "./browser-query-persistence";
import { createBrowserResourceChanges } from "./browser-resource-changes";

function clickDownload(document: Document, input: SaveFileInput): void {
  const blob = new Blob([input.bytes as BlobPart], { type: input.type });
  const href = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = href;
  anchor.download = input.suggestedName;
  anchor.click();
  URL.revokeObjectURL(href);
}

export async function browserPickFile(target: Window, accept: readonly string[] = []): Promise<PickedFile | null> {
  return new Promise((resolve) => {
    const input = target.document.createElement("input");
    input.type = "file";
    input.accept = accept.join(",");
    input.addEventListener("change", async () => {
      const file = input.files?.[0];
      if (!file) return resolve(null);
      resolve({ name: file.name, type: file.type, bytes: new Uint8Array(await file.arrayBuffer()) });
    }, { once: true });
    input.addEventListener("cancel", () => resolve(null), { once: true });
    input.click();
  });
}

export function readSafeArea(target: Window): SafeAreaInsets {
  const probe = target.document.createElement("div");
  probe.style.cssText = "position:fixed;visibility:hidden;padding:env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left)";
  target.document.body.append(probe);
  const style = target.getComputedStyle(probe); const number = (value: string) => Number.parseFloat(value) || 0;
  const insets = { top: number(style.paddingTop), right: number(style.paddingRight), bottom: number(style.paddingBottom), left: number(style.paddingLeft) };
  probe.remove(); return insets;
}

function browserNetwork(target: Window): NetworkState { return { connected: target.navigator.onLine, type: target.navigator.onLine ? "unknown" : "none" }; }

export function createBrowserPlatformBridge(target: Window = window): PlatformBridge {
  const canShare = typeof target.navigator.share === "function";
  // Storage access can throw; defer it to the adapter's reported failure path.
  const queryPersistence = createBrowserQueryPersistence(target);
  const resourceChanges = createBrowserResourceChanges(target);
  const NotificationApi = (target as Window & { Notification?: typeof Notification }).Notification;
  const standalone = target.matchMedia("(display-mode: standalone)").matches || Boolean((target.navigator as Navigator & { standalone?: boolean }).standalone);
  return {
    kind: standalone ? "mobile-web" : "browser",
    capabilities: {
      commands: false,
      windows: false,
      queryPersistence: true,
      resourceChanges: resourceChanges !== null,
      diagnostics: false,
      filePicker: true,
      fileSave: true,
      notifications: typeof NotificationApi === "function",
      updates: false,
      globalShortcut: false,
      fileDrop: false,
      share: canShare,
      connectionSettings: false,
      openPath: false,
    },
    safeArea: { top: 0, right: 0, bottom: 0, left: 0 },
    diagnostics: null,
    desktop: null,
    hosting: null,
    updates: null,
    connection: null,
    commands: null,
    queryPersistence,
    resourceChanges,
    openExternal: async (url) => { target.open(url, "_blank", "noopener,noreferrer"); },
    openAccount: async () => {
      const info = await serverInfoApi.get().catch(() => null);
      const origin = safeOrigin(info?.official_origin);
      target.open(origin ? `${origin}${ACCOUNT_HOME_PATH}` : ACCOUNT_HOME_PATH, "_blank", "noopener,noreferrer");
    },
    openConnection: async () => undefined,
    openWindow: async () => false,
    copyText: async (text) => target.navigator.clipboard.writeText(text),
    openPath: async () => false,
    pickFile: (accept) => browserPickFile(target, accept),
    saveFile: async (input) => { clickDownload(target.document, input); return true; },
    notify: async (input) => {
      if (!NotificationApi) return false;
      if (NotificationApi.permission === "default") await NotificationApi.requestPermission();
      if (NotificationApi.permission !== "granted") return false;
      new NotificationApi(input.title, input.body ? { body: input.body } : undefined);
      return true;
    },
    share: async (input: ShareInput) => {
      if (!canShare) return false;
      await target.navigator.share({
        ...(input.title ? { title: input.title } : {}),
        ...(input.text ? { text: input.text } : {}),
        ...(input.url ? { url: input.url } : {}),
      });
      return true;
    },
    getNetworkState: async () => browserNetwork(target),
    observeNetwork: (listener) => {
      const update = () => listener(browserNetwork(target)); target.addEventListener("online", update); target.addEventListener("offline", update);
      return () => { target.removeEventListener("online", update); target.removeEventListener("offline", update); };
    },
    observeLifecycle: (listener) => {
      const update = () => listener(target.document.visibilityState === "visible" ? "foreground" : "background");
      target.document.addEventListener("visibilitychange", update); return () => target.document.removeEventListener("visibilitychange", update);
    },
    // Browser Back/Forward belongs to the route controller. Native app/Universal
    // links enter through the Capacitor implementation instead.
    handleDeepLink: () => () => undefined,
    observeFileDrop: () => () => undefined,
  };
}
