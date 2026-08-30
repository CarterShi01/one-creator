import type { MouseEvent, ReactNode } from "react";
import { hrefWithParams, navigateWithParams } from "../url";

export function RouteLink({ route, children, className, title, onNavigate }: {
  route: Record<string, string>;
  children: ReactNode;
  className?: string;
  title?: string;
  onNavigate?: () => void;
}) {
  const follow = (event: MouseEvent<HTMLAnchorElement>) => {
    event.stopPropagation();
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    onNavigate?.();
    navigateWithParams(route);
  };
  return <a href={hrefWithParams(route)} className={`oc-route-link ${className ?? ""}`.trim()}
    title={title} onClick={follow}>{children}</a>;
}
