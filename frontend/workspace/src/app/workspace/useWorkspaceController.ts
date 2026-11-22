import { useEffect, useMemo } from "react";
import { getPlatformBridge } from "@/platform/runtime";
import { currentSurfacePlatform } from "@/platform/presentation";
import { activeDomain, navigationBranchesFor } from "@/app/navigation/navigation.model";
import { navigateWorkspace, useWorkspaceRoute } from "./workspace-route";
import { useConnectionState } from "@/query/connection-state";

export function useWorkspaceController() {
  const surface = useWorkspaceRoute();
  const branches = useMemo(() => navigationBranchesFor(currentSurfacePlatform()), []);
  const connection = useConnectionState();
  useEffect(() => {
    const platform = getPlatformBridge();
    const stopDeepLink = platform.handleDeepLink((url) => navigateWorkspace(`${url.pathname}${url.search}${url.hash}`));
    return stopDeepLink;
  }, []);
  return { surface, active: activeDomain(surface.route), branches, online: navigator.onLine && connection.network !== "offline" };
}
