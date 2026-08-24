/** Pure reverse-proxy configuration for OC App's single public facade. */
export interface GatewayConfig {
  port: number;
  host: string;
  appUrl: string;
  timeoutMs: number;
}

export function loadConfig(env: NodeJS.ProcessEnv = process.env): GatewayConfig {
  return {
    port: Number(env.OC_GATEWAY_PORT ?? 8790),
    host: env.OC_GATEWAY_HOST ?? "0.0.0.0",
    appUrl: (env.OC_APP_BASE_URL ?? "http://127.0.0.1:8932").replace(/\/+$/, ""),
    timeoutMs: Number(env.OC_GATEWAY_TIMEOUT_MS ?? 120_000),
  };
}

export const config = loadConfig();
