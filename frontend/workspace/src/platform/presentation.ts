import type { SurfacePlatform } from "@frontend/frontend-core";
import { getPlatformBridge } from "./runtime";

export type WorkspacePresentation = "browser" | "desktop";

let documentPresentation: WorkspacePresentation = "browser";

/** Set once by the application entry: the desktop client passes "desktop". */
export function initializeWorkspacePresentation(presentation: WorkspacePresentation): void {
  documentPresentation = presentation;
}

export function getWorkspacePresentation(): WorkspacePresentation {
  return documentPresentation;
}

/** The surface platform this document runs on: desktop client, browser, or mobile web. */
export function currentSurfacePlatform(): SurfacePlatform {
  if (documentPresentation === "desktop") return "desktop";
  return getPlatformBridge().kind === "mobile-web" ? "mobile" : "web";
}
