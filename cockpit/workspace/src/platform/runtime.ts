import { createBrowserPlatformBridge } from "./browser";
import type { PlatformBridge } from "./contract";

let bridge: PlatformBridge = createBrowserPlatformBridge();

export function getPlatformBridge(): PlatformBridge { return bridge; }

export async function initializePlatformBridge(target: Window = window): Promise<PlatformBridge> {
  bridge = createBrowserPlatformBridge(target);
  target.document.documentElement.dataset.ocPlatform = bridge.kind;
  target.document.documentElement.style.setProperty("--oc-native-safe-top", `${bridge.safeArea.top}px`);
  target.document.documentElement.style.setProperty("--oc-native-safe-right", `${bridge.safeArea.right}px`);
  target.document.documentElement.style.setProperty("--oc-native-safe-bottom", `${bridge.safeArea.bottom}px`);
  target.document.documentElement.style.setProperty("--oc-native-safe-left", `${bridge.safeArea.left}px`);
  return bridge;
}
