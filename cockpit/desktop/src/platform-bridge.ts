import { createBrowserPlatformBridge, type PlatformBridge } from "@/platform";

/**
 * Native host bridge as exposed by the Electron preload (reworked in P4).
 * Only the members this entry uses are declared here.
 */
interface NativeHost {
  readonly account?: { open(): Promise<void> | void };
  readonly connection?: { open(): Promise<void> | void };
}

function nativeHost(target: Window): NativeHost | undefined {
  return (target as Window & { oc?: NativeHost }).oc;
}

/** Legacy main-process interception of the custom protocol, used until the P4 preload lands. */
function openLegacyHostLink(target: Window, href: string): void {
  target.open(href, "_blank", "noopener,noreferrer");
}

export function createDesktopPlatformBridge(target: Window = window): PlatformBridge {
  const browser = createBrowserPlatformBridge(target);
  return {
    ...browser,
    kind: "desktop",
    capabilities: { ...browser.capabilities, connectionSettings: true },
    openAccount: async () => {
      const host = nativeHost(target);
      if (host?.account) await host.account.open();
      else openLegacyHostLink(target, "contextoctopus://account");
    },
    openConnection: async () => {
      const host = nativeHost(target);
      if (host?.connection) await host.connection.open();
      else openLegacyHostLink(target, "contextoctopus://connection");
    },
  };
}
