/**
 * Binds the pure views layer to the live `ApiClient` and to the session
 * context (principal from `/v1/me`, deployment addresses from `/v1/server-info`).
 */
import { CockpitApiError } from "@frontend/frontend-core";
import { apiClient, probeApi, type PrincipalProbe } from "../api-client";
import { queryClient } from "../client";
import { queryKeys } from "../keys";
import { safeOrigin, serverInfoQueries } from "../server-info.api";
import { rejected, type OcReader } from "./reader";
import type { DeploymentAddresses } from "./runtime";
import type { ViewPrincipal } from "./space";

function json(method: "POST" | "DELETE", body?: Record<string, unknown>): RequestInit {
  return body === undefined
    ? { method }
    : { method, headers: { "content-type": "application/json" }, body: JSON.stringify(body) };
}

export const ocReader: OcReader = {
  async get(path, signal) {
    try {
      return await apiClient.get<unknown>(path, signal);
    } catch (error) {
      if (error instanceof CockpitApiError && error.status === 404) return null;
      throw error;
    }
  },
  post: (path, body) => apiClient.request<unknown>(path, json("POST", body)),
  async account(path, method, body) {
    const value = method === "GET"
      ? await apiClient.get<unknown>(path)
      : await apiClient.request<unknown>(path, json(method, body));
    return value != null && typeof value === "object" && !Array.isArray(value)
      ? value as Record<string, unknown> : {};
  },
};

/** The signed-in principal, from the cached `/v1/me` probe (fetched when absent). */
export async function currentPrincipal(signal?: AbortSignal): Promise<ViewPrincipal> {
  const cached = queryClient.getQueryData<PrincipalProbe>(queryKeys.probe.principal());
  const probe = cached?.principal ? cached : await probeApi.principal(signal);
  const principal = probe.principal;
  if (!principal) throw rejected(401, "unauthorized", "未登录或会话已过期");
  return { id: principal.id, kind: principal.kind, permissions: principal.permissions ?? [] };
}

/** The deployment addresses formerly injected into Panel through its environment. */
export async function deploymentAddresses(): Promise<DeploymentAddresses> {
  const info = await queryClient.fetchQuery(serverInfoQueries.get()).catch(() => null);
  const browserOrigin = typeof window !== "undefined" && /^https?:$/.test(window.location.protocol)
    ? window.location.origin : "";
  return {
    publicOrigin: safeOrigin(info?.public_origin) ?? browserOrigin,
    workbenchUrl: typeof info?.workbench?.url === "string" ? info.workbench.url : "",
    workbenchSsoEnabled: info?.workbench?.sso_enabled === true,
  };
}
