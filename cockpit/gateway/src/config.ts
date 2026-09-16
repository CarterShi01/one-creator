/** Pure reverse-proxy configuration for OC App's single public facade. */
export interface GatewayConfig {
  port: number;
  host: string;
  appUrl: string;
  timeoutMs: number;
}

export function loadConfig(env: NodeJS.ProcessEnv = process.env): GatewayConfig {
  const appUrl = env.OC_APP_BASE_URL?.trim();
  if (!appUrl) throw new Error("OC_APP_BASE_URL is required");
  return {
    port: Number(env.OC_GATEWAY_PORT ?? 8790),
    host: env.OC_GATEWAY_HOST ?? "0.0.0.0",
    appUrl: appUrl.replace(/\/+$/, ""),
    timeoutMs: Number(env.OC_GATEWAY_TIMEOUT_MS ?? 120_000),
  };
}

export const config = loadConfig();
