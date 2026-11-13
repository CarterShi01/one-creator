import { useSyncExternalStore } from "react";

export function navigateClient(href: string, target: Window = window): void {
  const current = new URL(target.location.href);
  const next = new URL(href, current);
  if (next.protocol !== current.protocol || next.hostname !== current.hostname || next.port !== current.port
    || next.username || next.password || !["/connect", "/cockpit"].includes(next.pathname)) {
    throw new TypeError("只允许在 OC 本机页面之间切换。");
  }
  const destination = `${next.pathname}${next.search}${next.hash}`;
  target.dispatchEvent(new Event("cockpit-before-navigate"));
  if (`${current.pathname}${current.search}${current.hash}` !== destination) target.history.pushState(null, "", destination);
  target.dispatchEvent(new Event("cockpit-route-change"));
}

export function useClientLocation(): string {
  return useSyncExternalStore(
    (listener) => {
      window.addEventListener("popstate", listener);
      window.addEventListener("cockpit-route-change", listener);
      return () => {
        window.removeEventListener("popstate", listener);
        window.removeEventListener("cockpit-route-change", listener);
      };
    },
    () => `${window.location.pathname}${window.location.search}${window.location.hash}`,
  );
}
