import { useEffect, useMemo } from "react";
import type { HomeComponentId } from "@oc/contract/home";
import { getPlatformBridge } from "@/platform/runtime";
import { currentSurfacePlatform } from "@/platform/presentation";
import { activeDomain, ALL_HOME_COMPONENTS, navigationBranchesFor } from "@/app/navigation/navigation.model";
import { navigateWorkspace, useWorkspaceRoute } from "./workspace-route";
import { useConnectionState } from "@/query/connection-state";

export function useWorkspaceController() {
  const surface = useWorkspaceRoute();
  // The product never reads the official account service: component
  // enablement used to come from the same-origin Panel `/api/home`, which no
  // longer exists on an OC instance. Every component stays available.
  const enabledComponents = useMemo(() => new Set<HomeComponentId>(ALL_HOME_COMPONENTS), []);
  const branches = useMemo(() => navigationBranchesFor(enabledComponents, currentSurfacePlatform()), [enabledComponents]);
  const connection = useConnectionState();
  useEffect(() => {
    const platform = getPlatformBridge();
    const stopDeepLink = platform.handleDeepLink((url) => navigateWorkspace(`${url.pathname}${url.search}${url.hash}`));
    return stopDeepLink;
  }, []);
  return { surface, active: activeDomain(surface.route), enabledComponents, branches, online: navigator.onLine && connection.network !== "offline" };
}
