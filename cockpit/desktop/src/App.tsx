import { WorkspaceApplication } from "@cockpit/workspace";
import { DesktopWorkspaceShell } from "./app/shell/DesktopWorkspaceShell";

export function DesktopApplication() {
  return <WorkspaceApplication shell={DesktopWorkspaceShell} />;
}
