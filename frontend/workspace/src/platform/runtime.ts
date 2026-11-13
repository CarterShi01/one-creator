import { createBrowserPlatformBridge } from "./browser";
import type { PlatformBridge } from "./contract";
import { configureDiagnostics, installDiagnosticCapture } from "./diagnostics";

let bridge: PlatformBridge = createBrowserPlatformBridge();
let stopDiagnostics: (() => void) | undefined;

export function getPlatformBridge(): PlatformBridge { return bridge; }

/**
 * Install the platform bridge for this document. A native entry (the desktop
 * client) passes its own bridge; the web build uses the browser default.
 */
export async function initializePlatformBridge(target: Window = window, override?: PlatformBridge): Promise<PlatformBridge> {
  bridge = override ?? createBrowserPlatformBridge(target);
  configureDiagnostics(bridge.diagnostics);
  stopDiagnostics?.();
  stopDiagnostics = installDiagnosticCapture(target);
  target.document.documentElement.dataset.ocPlatform = bridge.kind;
  target.document.documentElement.style.setProperty("--oc-native-safe-top", `${bridge.safeArea.top}px`);
  target.document.documentElement.style.setProperty("--oc-native-safe-right", `${bridge.safeArea.right}px`);
  target.document.documentElement.style.setProperty("--oc-native-safe-bottom", `${bridge.safeArea.bottom}px`);
  target.document.documentElement.style.setProperty("--oc-native-safe-left", `${bridge.safeArea.left}px`);
  return bridge;
}
