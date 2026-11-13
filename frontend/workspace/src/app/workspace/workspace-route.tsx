import { useEffect, useState, type MouseEvent, type ReactNode } from "react";
import { canonicalizeRoute, resolveSurface } from "@frontend/frontend-core";

export function currentWorkspaceHref(): string {
  return `${window.location.pathname}${window.location.search}${window.location.hash}`;
}

export function requestFocusRestoration(): void {
  window.dispatchEvent(new Event("cockpit-focus-restoration"));
}

export function navigateWorkspace(href: string, restoreFocus = false): void {
  window.dispatchEvent(new Event("cockpit-before-navigate"));
  window.history.pushState(null, "", canonicalizeRoute(href).href);
  window.dispatchEvent(new Event("cockpit-route-change"));
  if (restoreFocus) window.setTimeout(requestFocusRestoration);
}

export function useWorkspaceRoute() {
  const [href, setHref] = useState(currentWorkspaceHref);
  useEffect(() => {
    const update = () => {
      if (!["/", "/cockpit", "/cockpit/"].includes(window.location.pathname)) return;
      const current = currentWorkspaceHref();
      const canonical = canonicalizeRoute(current);
      if (canonical.href !== current) window.history.replaceState(null, "", canonical.href);
      setHref(currentWorkspaceHref());
    };
    const restore = () => { update(); window.setTimeout(requestFocusRestoration); };
    update();
    window.addEventListener("popstate", restore);
    window.addEventListener("cockpit-route-change", update);
    return () => {
      window.removeEventListener("popstate", restore);
      window.removeEventListener("cockpit-route-change", update);
    };
  }, []);
  return resolveSurface(href);
}

export function WorkspaceLink({ href, current, className, children, onNavigate }: {
  readonly href: string;
  readonly current?: boolean;
  readonly className?: string;
  readonly children: ReactNode;
  readonly onNavigate?: (() => void) | undefined;
}) {
  const target = href;
  const follow = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    navigateWorkspace(target, event.detail === 0);
    onNavigate?.();
  };
  return <a href={target} className={className} aria-current={current ? "page" : undefined} onClick={follow}>{children}</a>;
}
