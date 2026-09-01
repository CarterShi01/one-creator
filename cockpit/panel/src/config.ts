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

function required(name: string): string {
  const value = envStr(name, "");
  if (!value) throw new Error(`${name} is required when OC_OIDC_PROVIDER_ENABLED=1`);
  return value;
}

const login: LoginConfig = {
  ttlSec: envNum("OC_SESSION_TTL_SEC", 7 * 24 * 3600),
  cookieSecure: process.env.OC_COOKIE_SECURE !== "0",
};
const bypassCredential = envStr("OC_LOGIN_BYPASS_PRINCIPAL_TOKEN", "");
const loginBypass = process.env.OC_LOGIN_BYPASS === "1" && Boolean(bypassCredential)
  && ["127.0.0.1", "localhost", "::1"].includes(envStr("OC_PANEL_HOST", "127.0.0.1"));
const oidcEnabled = process.env.OC_OIDC_PROVIDER_ENABLED === "1";

const oidc = oidcEnabled ? {
  issuer: required("OC_OIDC_ISSUER").replace(/\/+$/, ""),
  clientId: required("OC_OMNIGENT_OIDC_CLIENT_ID"),
  clientSecret: required("OC_OMNIGENT_OIDC_CLIENT_SECRET"),
  redirectUri: required("OC_OMNIGENT_OIDC_REDIRECT_URI"),
  signingPrivateKeyBase64: required("OC_OIDC_SIGNING_PRIVATE_KEY_B64"),
  identityDomain: envStr("OC_OIDC_IDENTITY_DOMAIN", "accounts.one-creator.local")
    .toLowerCase().replace(/^@/, ""),
  cookieSecure: process.env.OC_COOKIE_SECURE !== "0",
} : null;

const workbenchAuth = oidcEnabled ? {
  publicUrl: required("OC_OMNIGENT_WORKBENCH_URL").replace(/\/+$/, ""),
  completionPath: "/auth/oc-complete",
} : null;

export const config = {
  host: envStr("OC_PANEL_HOST", "127.0.0.1"),
  port: envNum("OC_PANEL_PORT", 8787),
  appBaseUrl: envStr("OC_APP_BASE_URL", "").replace(/\/+$/, ""),
  login,
  loginBypass,
  bypassCredential: loginBypass ? bypassCredential : "",
  oidc,
  workbenchAuth,
  input: { maxInputChars: envNum("OC_PANEL_MAX_INPUT_CHARS", 4000) },
};
