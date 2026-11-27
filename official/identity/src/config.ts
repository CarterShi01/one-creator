/**
 * Official identity configuration.
 *
 * The official plane owns WorkOS sign-in, official Accounts, Instance claims,
 * activation and identity handoff signing. It never talks to a user's OC App:
 * there is deliberately no OC App base URL, assertion secret or bootstrap
 * Instance here.
 */

import type { WorkosIdentityConfig } from "./identity-client.js";
import { sharingConfig } from "./sharing/config.js";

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

function required(name: string, feature: string): string {
  const value = envStr(name, "");
  if (!value) throw new Error(`${name} is required when ${feature}`);
  return value;
}

export interface OfficialLoginConfig {
  readonly ttlSec: number;
  readonly cookieSecure: boolean;
}

const login: OfficialLoginConfig = {
  ttlSec: envNum("OC_SESSION_TTL_SEC", 7 * 24 * 3600),
  cookieSecure: process.env.OC_COOKIE_SECURE !== "0",
};

const previewCodeSha256 = envStr("OC_PREVIEW_ACCESS_CODE_SHA256", "").toLowerCase();
const previewSessionSecretBase64 = envStr("OC_PREVIEW_SESSION_SECRET_B64", "");
if (Boolean(previewCodeSha256) !== Boolean(previewSessionSecretBase64)) {
  throw new Error("OC_PREVIEW_ACCESS_CODE_SHA256 and OC_PREVIEW_SESSION_SECRET_B64 must be set together");
}
const previewAccess = previewCodeSha256 ? {
  codeSha256: previewCodeSha256,
  sessionSecretBase64: previewSessionSecretBase64,
  ttlSec: envNum("OC_PREVIEW_SESSION_TTL_SEC", 30 * 24 * 3600),
  cookieSecure: login.cookieSecure,
} : null;

const identityProvider = envStr("OC_IDENTITY_PROVIDER", "");
if (!new Set(["", "workos"]).has(identityProvider)) {
  throw new Error("OC_IDENTITY_PROVIDER must be workos (or unset) for the official identity service");
}
const identityEnabled = identityProvider === "workos";
const homeEnabled = process.env.OC_HOME_ENABLED === "1";
const billingMode = process.env.OC_BILLING_PROVIDER === "preview" ? "preview" as const : "disabled" as const;

const homePublicOrigin = homeEnabled
  ? required("OC_HOME_PUBLIC_ORIGIN", "OC_HOME_ENABLED=1").replace(/\/+$/, "") : "";
const personalReleaseValues = homeEnabled ? {
  installerUrl: envStr("OC_HOME_INSTALLER_URL", ""),
  installerSha256: envStr("OC_HOME_INSTALLER_SHA256", ""),
  releaseUrl: envStr("OC_HOME_PERSONAL_RELEASE_URL", ""),
  releaseVersion: envStr("OC_HOME_PERSONAL_RELEASE_VERSION", ""),
} : null;
const marketplaceUrl = homeEnabled ? envStr("OC_HOME_MARKETPLACE_URL", "") : "";
const installerPublication = personalReleaseValues
  && Object.values(personalReleaseValues).every(Boolean)
  ? { officialHome: homePublicOrigin, ...personalReleaseValues, marketplaceUrl: marketplaceUrl || null }
  : null;
if (personalReleaseValues && Object.values(personalReleaseValues).some(Boolean) && !installerPublication) {
  throw new Error("Personal release publication requires all OC_HOME_INSTALLER_* and OC_HOME_PERSONAL_RELEASE_* values");
}
if (marketplaceUrl && !installerPublication) {
  throw new Error("Marketplace publication requires a complete Personal release publication");
}

const identity: WorkosIdentityConfig | null = identityEnabled ? {
  clientId: required("WORKOS_CLIENT_ID", "OC_IDENTITY_PROVIDER=workos"),
  apiKey: required("WORKOS_API_KEY", "OC_IDENTITY_PROVIDER=workos"),
  redirectUri: required("WORKOS_REDIRECT_URI", "OC_IDENTITY_PROVIDER=workos"),
  issuer: envStr("OC_IDENTITY_ISSUER", "https://api.workos.com/"),
  authorizationEndpoint: envStr(
    "WORKOS_AUTHORIZATION_ENDPOINT", "https://api.workos.com/user_management/authorize",
  ),
  authenticationEndpoint: envStr(
    "WORKOS_AUTHENTICATION_ENDPOINT", "https://api.workos.com/user_management/authenticate",
  ),
  logoutEndpoint: envStr(
    "WORKOS_LOGOUT_ENDPOINT", "https://api.workos.com/user_management/sessions/logout",
  ),
  logoutReturnUri: required("WORKOS_LOGOUT_RETURN_URI", "OC_IDENTITY_PROVIDER=workos"),
  exchangeTimeoutMs: Math.min(60_000, Math.max(1_000, envNum("OC_IDENTITY_EXCHANGE_TIMEOUT_MS", 12_000))),
} : null;

/**
 * Outbound connections to the identity provider.
 *
 * Node tries each address family for only 250 ms by default. From a network
 * where the provider's IPv6 address is not routable and its IPv4 handshake is
 * slower than that, every attempt is abandoned and the code exchange times out
 * although the provider is up. A longer per-attempt window keeps the automatic
 * family selection and lets the slower family finish.
 */
const network = {
  autoSelectFamilyAttemptTimeoutMs: Math.min(
    30_000, Math.max(250, envNum("OC_IDENTITY_FAMILY_ATTEMPT_TIMEOUT_MS", 2_500)),
  ),
  /** 0 disables the reachability check. */
  upstreamProbeIntervalMs: Math.max(0, envNum("OC_IDENTITY_UPSTREAM_PROBE_INTERVAL_SEC", 300)) * 1_000,
};

const home = homeEnabled ? {
  stateDir: required("OC_HOME_STATE_DIR", "OC_HOME_ENABLED=1"),
  claimHashSecretBase64: required("OC_HOME_CLAIM_HASH_SECRET_B64", "OC_HOME_ENABLED=1"),
  billingMode,
  installerPublication,
  handoff: {
    issuer: homePublicOrigin,
    signingPrivateKeyBase64: required(
      "OC_HOME_HANDOFF_SIGNING_PRIVATE_KEY_B64", "OC_HOME_ENABLED=1",
    ),
  },
  activation: billingMode === "preview" ? {
    signingPrivateKeyBase64: required(
      "OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64", "OC_BILLING_PROVIDER=preview",
    ),
    issuer: required("OC_HOME_ACTIVATION_ISSUER", "OC_BILLING_PROVIDER=preview").replace(/\/+$/, ""),
  } : null,
} : null;

export const config = {
  host: envStr("OC_IDENTITY_HOST", envStr("OC_PANEL_HOST", "127.0.0.1")),
  // 18787: never the product-standard private OC Edge port 127.0.0.1:8787.
  port: envNum("OC_IDENTITY_PORT", envNum("OC_PANEL_PORT", 18787)),
  login,
  network,
  previewAccess,
  identity,
  home,
  sharing: sharingConfig(process.env, homeEnabled),
};
