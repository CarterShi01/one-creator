export type WorkspacePresentation = "browser" | "desktop";

export const DESKTOP_ACCOUNT_HREF = "contextoctopus://account";
export const DESKTOP_CONNECTION_HREF = "contextoctopus://connection";

export function readWorkspacePresentation(href: string | URL): WorkspacePresentation {
  return new URL(href, "https://cockpit.invalid").searchParams.get("surface") === "desktop" ? "desktop" : "browser";
}

let documentPresentation: WorkspacePresentation | undefined;

export function initializeWorkspacePresentation(presentation: WorkspacePresentation): void {
  documentPresentation = presentation;
}

export function getWorkspacePresentation(): WorkspacePresentation {
  return documentPresentation ??= readWorkspacePresentation(window.location.href);
}

/** Retains document presentation only on local Workspace destinations, not utility/auth links. */
export function withWorkspacePresentation(
  href: string,
  presentation: WorkspacePresentation = getWorkspacePresentation(),
  baseHref: string = window.location.href,
): string {
  const base = new URL(baseHref);
  const target = new URL(href, base);
  if (target.origin !== base.origin || !["/", "/cockpit", "/cockpit/"].includes(target.pathname)) return href;
  if (presentation === "desktop") target.searchParams.set("surface", "desktop");
  return `${target.pathname}${target.search}${target.hash}`;
}
