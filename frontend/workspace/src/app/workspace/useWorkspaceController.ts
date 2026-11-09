import { useEffect, useMemo, useState } from "react";
import type { HomeComponentId } from "@oc/contract/home";
import { getPlatformBridge } from "@/platform/runtime";
import { currentSurfacePlatform } from "@/platform/presentation";
import { activeDomain, ALL_HOME_COMPONENTS, navigationBranchesFor } from "@/app/navigation/navigation.model";
import { navigateWorkspace, useWorkspaceRoute } from "./workspace-route";

export function useWorkspaceController() {
  const surface = useWorkspaceRoute();
  // The product never reads the official account service: component
  // enablement used to come from the same-origin Panel `/api/home`, which no
  // longer exists on an OC instance. Every component stays available.
  const enabledComponents = useMemo(() => new Set<HomeComponentId>(ALL_HOME_COMPONENTS), []);
  const branches = useMemo(() => navigationBranchesFor(enabledComponents, currentSurfacePlatform()), [enabledComponents]);
  const [online, setOnline] = useState(navigator.onLine);
  useEffect(() => {
    const platform = getPlatformBridge();
    const stopDeepLink = platform.handleDeepLink((url) => navigateWorkspace(`${url.pathname}${url.search}${url.hash}`));
    const stopNetwork = platform.observeNetwork((state) => {
      setOnline(state.connected);
      document.documentElement.dataset.ocNetwork = state.connected ? state.type : "none";
      window.dispatchEvent(new Event(state.connected ? "online" : "offline"));
    });
    const stopLifecycle = platform.observeLifecycle((state) => {
      document.documentElement.dataset.ocLifecycle = state;
      if (state === "foreground") window.dispatchEvent(new Event("cockpit-platform-resume"));
    });
    void platform.getNetworkState().then((state) => { document.documentElement.dataset.ocNetwork = state.connected ? state.type : "none"; });
    return () => { stopDeepLink(); stopNetwork(); stopLifecycle(); };
  }, []);
  return { surface, active: activeDomain(surface.route), enabledComponents, branches, online };
}
