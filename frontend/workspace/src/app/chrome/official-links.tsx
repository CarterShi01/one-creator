import { useQuery } from "@tanstack/react-query";
import { safeOrigin, serverInfoQueries } from "@/query/server-info.api";
import { ACCOUNT_HOME_PATH } from "@/platform/product-entry";
import { getPlatformBridge } from "@/platform/runtime";
import { getWorkspacePresentation } from "@/platform/presentation";

/** The official website origin announced by this OC server, or null when it has none. */
export function useOfficialOrigin(): string | null {
  const info = useQuery(serverInfoQueries.get());
  return safeOrigin(info.data?.official_origin);
}

/** Official Account management for a browser: the official site's /account. */
export function officialAccountHref(origin: string | null): string {
  return origin ? `${origin}${ACCOUNT_HOME_PATH}` : ACCOUNT_HOME_PATH;
}

/**
 * Account settings entry. The desktop client opens Account through its
 * platform bridge; the browser links to the official site's Account page.
 */
export function AccountSettingsLink({ children }: { readonly children: string }) {
  const origin = useOfficialOrigin();
  if (getWorkspacePresentation() === "desktop") {
    return <button type="button" className="oc-account-settings-link" onClick={() => { void getPlatformBridge().openAccount(); }}>{children}</button>;
  }
  return <a href={officialAccountHref(origin)}>{children}</a>;
}
