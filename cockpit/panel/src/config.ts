/** Public Panel transport configuration. Identity belongs to OC App Account. */

import type { LoginConfig } from "./session.js";

export function envStr(name: string, dflt: string): string {
  const value = process.env[name];
  return value == null || value.trim() === "" ? dflt : value;
}

export function envNum(name: string, dflt: number): number {
  const value = process.env[name];
  if (value == null || value.trim() === "") return dflt;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : dflt;
}

const login: LoginConfig = {
  ttlSec: envNum("OC_SESSION_TTL_SEC", 7 * 24 * 3600),
  cookieSecure: process.env.OC_COOKIE_SECURE !== "0",
};
const bypassCredential = envStr("OC_LOGIN_BYPASS_PRINCIPAL_TOKEN", "");
const loginBypass = process.env.OC_LOGIN_BYPASS === "1" && Boolean(bypassCredential)
  && ["127.0.0.1", "localhost", "::1"].includes(envStr("OC_PANEL_HOST", "127.0.0.1"));

export const config = {
  host: envStr("OC_PANEL_HOST", "127.0.0.1"),
  port: envNum("OC_PANEL_PORT", 8787),
  appBaseUrl: envStr("OC_APP_BASE_URL", "").replace(/\/+$/, ""),
  login,
  loginBypass,
  bypassCredential: loginBypass ? bypassCredential : "",
  input: { maxInputChars: envNum("OC_PANEL_MAX_INPUT_CHARS", 4000) },
};
