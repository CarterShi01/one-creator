/**
 * Gateway configuration, entirely from environment variables, never read
 * from a file.
 *
 * The key property of the tunnel design: the tunnel is transparent to the
 * code, and the only difference between local and production is the
 * private-side root URL — a local mock address versus a production tailnet
 * address. So working locally means the business logic works; deployment
 * only adds network reachability on top.
 *
 * No real IP address is ever written here — this file is published to a
 * public mirror repository, and git history cannot be erased, so writing
 * one in leaves rotation as the only remedy.
 */
export interface GatewayConfig {
  port: number;
  host: string;
  /** Contexture OC App MCP root. */
  appUrl: string;
  /** Distribution's bundle/bootstrap root. */
  distributionUrl: string;
  /** Distribution's public hash-only admission endpoint. */
  admissionUrl: string;
  /** Locally allowed plaintext tokens. Empty means dev mode, unguarded; a
  public deployment must set it. */
  accessTokens: string[];
  /** A token-to-hand-identity mapping. Falls back to the first 8
  characters of the token's hash when absent. */
  handMap: Map<string, string>;
  /**
   * This gateway's own public base address. Empty means undeclared.
   *
   * The one purpose: the private side stamps its own address into a
   * generated install script for a hand to use as its default connection
   * target. The gateway strips the Host header as a hop-by-hop header when
   * forwarding, so the private side only ever sees the tailnet address —
   * a script stamped with that address is completely unreachable for a
   * public-side hand. So the gateway must tell the private side what
   * address to stamp instead.
   *
   * Why the client's own Host header is never forwarded for this purpose:
   * that would let the caller decide what address gets stamped — a single
   * forged Host header could make the private side produce an install
   * script pointing anywhere. Driving this from configuration makes it unforgeable.
   */
  publicBase: string;
  /**
   * A local-debugging-only flag that explicitly disables admission,
   * requiring an exact match on the string "1".
   *
   * Why an explicit switch rather than treating an unconfigured token list
   * as dev mode: this service defaults to binding all interfaces and sits
   * directly in front of full private-side read/write access. An implicit
   * open-by-default would mean one missing environment variable turns into
   * anonymous public write access to the source of truth — a default that
   * must never exist.
   */
  devOpen: boolean;
  /** The upstream timeout in milliseconds. */
  timeoutMs: number;
}

function list(v: string | undefined): string[] {
  return (v ?? "").split(",").map((s) => s.trim()).filter(Boolean);
}

export function loadConfig(env: NodeJS.ProcessEnv = process.env): GatewayConfig {
  const handMap = new Map<string, string>();
  for (const pair of list(env.OC_HAND_MAP)) {
    const i = pair.indexOf(":");
    if (i > 0) handMap.set(pair.slice(0, i).trim(), pair.slice(i + 1).trim());
  }
  return {
    port: Number(env.OC_GATEWAY_PORT ?? 8790),
    host: env.OC_GATEWAY_HOST ?? "0.0.0.0",
    appUrl: (env.OC_APP_MCP_URL ?? "http://127.0.0.1:8940").replace(/\/+$/, ""),
    distributionUrl: (env.OC_DISTRIBUTION_URL ?? "http://127.0.0.1:8950").replace(/\/+$/, ""),
    admissionUrl: (env.OC_ADMISSION_URL ?? env.OC_DISTRIBUTION_URL ?? "http://127.0.0.1:8950").replace(/\/+$/, ""),
    accessTokens: list(env.OC_ACCESS_TOKENS),
    handMap,
    publicBase: (env.OC_GATEWAY_PUBLIC_URL ?? "").replace(/\/+$/, ""),
    devOpen: env.OC_GATEWAY_DEV_OPEN === "1",
    timeoutMs: Number(env.OC_GATEWAY_TIMEOUT_MS ?? 120_000),
  };
}

export const config = loadConfig();
