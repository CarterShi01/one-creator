/** Fixed-path routing for the single tailnet port admitted during migration. */
export function upstreamFor(rawPath, env = process.env) {
  const path = String(rawPath || "/").split("?", 1)[0];
  if (path === "/mcp") return env.OC_EDGE_APP_URL || "http://oc-app:8940";
  if (
    path === "/admission" || path === "/oc" || path.startsWith("/bundle/")
    || path === "/v1/admission" || path === "/v1/hands" || path.startsWith("/v1/hands/")
  ) return env.OC_EDGE_DISTRIBUTION_URL || "http://distribution:8950";
  if (path === "/v1/account" || path.startsWith("/v1/account/")) {
    return env.OC_EDGE_ACCOUNT_URL || "http://oc-account-api:8941";
  }
  if (path === "/v1/agent-runs" || path.startsWith("/v1/agent-runs/")) {
    return env.OC_EDGE_RUNNER_URL || "http://oc-runner-relay:8970";
  }
  if (path.startsWith("/v1/")) {
    return env.OC_EDGE_COCKPIT_URL || "http://oc-cockpit-backend:8948";
  }
  return null;
}
