import type { PickedFile, PlatformBridge, SaveFileInput, ShareInput } from "./contract";

function clickDownload(document: Document, input: SaveFileInput): void {
  const blob = new Blob([input.bytes as BlobPart], { type: input.type });
  const href = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = href;
  anchor.download = input.suggestedName;
  anchor.click();
  URL.revokeObjectURL(href);
}

async function browserPickFile(target: Window, accept: readonly string[] = []): Promise<PickedFile | null> {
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

export function createBrowserPlatformBridge(target: Window = window): PlatformBridge {
  const canShare = typeof target.navigator.share === "function";
  const NotificationApi = (target as Window & { Notification?: typeof Notification }).Notification;
  return {
    kind: "browser",
    capabilities: {
      filePicker: true,
      fileSave: true,
      notifications: typeof NotificationApi === "function",
      share: canShare,
      embeddedWorkbench: true,
    },
    safeArea: { top: 0, right: 0, bottom: 0, left: 0 },
    openExternal: async (url) => { target.open(url, "_blank", "noopener,noreferrer"); },
    copyText: async (text) => target.navigator.clipboard.writeText(text),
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
    handleDeepLink: (listener) => {
      const handler = () => listener(new URL(target.location.href));
      target.addEventListener("popstate", handler);
      target.addEventListener("hashchange", handler);
      return () => {
        target.removeEventListener("popstate", handler);
        target.removeEventListener("hashchange", handler);
      };
    },
  };
}
