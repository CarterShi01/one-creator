import { WorkspaceApplication } from "@frontend/workspace";
import { DesktopWorkspaceShell } from "./app/shell/DesktopWorkspaceShell";

export function DesktopApplication() {
  return <WorkspaceApplication shell={DesktopWorkspaceShell} />;
}
