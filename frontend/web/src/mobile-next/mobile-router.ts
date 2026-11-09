import { useEffect, useState } from "react";

export type MobileRoute = "messages" | "chat" | "work";

function routeOf(pathname: string): MobileRoute {
  if (pathname === "/m/chat") return "chat";
  if (pathname === "/m/work") return "work";
  return "messages";
}

export function mobileHref(route: MobileRoute): string {
  return route === "messages" ? "/m" : `/m/${route}`;
}

export function navigateMobile(route: MobileRoute, replace = false): void {
  window.history[replace ? "replaceState" : "pushState"](null, "", mobileHref(route));
  window.dispatchEvent(new Event("oc-mobile-next-route"));
}

export function useMobileRoute(): MobileRoute {
  const [route, setRoute] = useState(() => routeOf(window.location.pathname));
  useEffect(() => {
    const update = () => setRoute(routeOf(window.location.pathname));
    window.addEventListener("popstate", update);
    window.addEventListener("oc-mobile-next-route", update);
    return () => { window.removeEventListener("popstate", update); window.removeEventListener("oc-mobile-next-route", update); };
  }, []);
  return route;
}
