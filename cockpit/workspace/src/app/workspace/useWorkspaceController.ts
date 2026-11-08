import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { HomeComponentId } from "@oc/contract/home";
import { homeQueries } from "@/query";
import { getPlatformBridge } from "@/platform/runtime";
import { activeDomain, ALL_HOME_COMPONENTS, navigationBranchesFor } from "@/app/navigation/navigation.model";
import { navigateWorkspace, useWorkspaceRoute } from "./workspace-route";

export function useWorkspaceController() {
  const surface = useWorkspaceRoute();
  const officialHome = useQuery({ ...homeQueries.current(), retry: false });
  const enabledComponents = useMemo(() => {
    if (officialHome.data?.kind !== "ready") return new Set<HomeComponentId>(ALL_HOME_COMPONENTS);
    const home = officialHome.data.home;
    const instance = home.instances.find((candidate) => candidate.id === home.primary_instance_id) ?? home.instances[0];
    return new Set<HomeComponentId>(instance?.enabled_components ?? ALL_HOME_COMPONENTS);
  }, [officialHome.data]);
  const branches = useMemo(() => navigationBranchesFor(enabledComponents), [enabledComponents]);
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
