import { useSyncExternalStore } from "react";

export type MobileRoute = "messages" | "work" | "library" | "user" | "desktop";

function routeOf(pathname: string): MobileRoute {
  if (pathname === "/m/work") return "work";
  if (pathname === "/m/library") return "library";
  if (pathname === "/m/user") return "user";
  if (pathname === "/m/desktop" || pathname === "/m/review") return "desktop";
  return "messages";
}

export function mobileHref(route: MobileRoute): string {
  return route === "messages" ? "/m" : `/m/${route}`;
}

export function navigateMobile(route: MobileRoute, replace = false): void {
  navigateMobileHref(mobileHref(route), replace);
}

export function mobileTaskHref(id: string): string {
  if (!/^\d+$/.test(id)) throw new TypeError("任务编号无效。");
  return `/m/work?task=${encodeURIComponent(id)}`;
}

export function navigateMobileHref(href: string, replace = false): void {
  const target = new URL(href, window.location.href);
  if (target.origin !== window.location.origin || !["/m", "/m/work", "/m/library", "/m/user", "/m/desktop", "/m/review"].includes(target.pathname)
    || target.username || target.password) throw new TypeError("手机页面地址无效。");
  window.history[replace ? "replaceState" : "pushState"](null, "", `${target.pathname}${target.search}${target.hash}`);
  window.dispatchEvent(new Event("oc-mobile-next-route"));
}

export function useMobileLocation(): string {
  return useSyncExternalStore((update) => {
    window.addEventListener("popstate", update);
    window.addEventListener("oc-mobile-next-route", update);
    return () => { window.removeEventListener("popstate", update); window.removeEventListener("oc-mobile-next-route", update); };
  }, () => `${window.location.pathname}${window.location.search}`);
}
export function useMobileRoute(): MobileRoute { return routeOf(useMobileLocation().split("?", 1)[0]!); }

export function mobileUserHref(view = "inbox", values: Readonly<Record<string, string>> = {}): string {
  return `/m/user?${new URLSearchParams({ view, ...values })}`;
}
