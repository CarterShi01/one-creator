import {
  canonicalizeRoute,
  patchRoute,
  resolveSurface,
  type RoutePatch,
  type SurfaceResolution,
} from "@frontend/frontend-core";

export * from "@frontend/frontend-core";

export interface BrowserRouteController {
  current(): SurfaceResolution;
  canonicalize(): SurfaceResolution;
  navigate(patch: RoutePatch): SurfaceResolution;
  subscribe(listener: () => void): () => void;
}

export function createBrowserRouteController(target: Window = window): BrowserRouteController {
  const currentHref = () => `${target.location.pathname}${target.location.search}${target.location.hash}`;
  const emit = () => target.dispatchEvent(new Event("cockpit-route-change"));
  return {
    current: () => resolveSurface(currentHref()),
    canonicalize: () => {
      const canonical = canonicalizeRoute(currentHref());
      if (canonical.changed) target.history.replaceState(null, "", canonical.href);
      return resolveSurface(canonical.href);
    },
    navigate: (patch) => {
      const next = patchRoute(currentHref(), patch);
      if (next.history === "push") target.history.pushState(null, "", next.href);
      else target.history.replaceState(null, "", next.href);
      emit();
      return resolveSurface(next.href);
    },
    subscribe: (listener) => {
      target.addEventListener("popstate", listener);
      target.addEventListener("cockpit-route-change", listener);
      return () => {
        target.removeEventListener("popstate", listener);
        target.removeEventListener("cockpit-route-change", listener);
      };
    },
  };
}
