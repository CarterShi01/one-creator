/** Public Panel transport configuration. Identity belongs to OC App Account. */

import type { LoginConfig } from "./session.js";
import type { WorkosIdentityConfig } from "./identity-client.js";
import type { HomeHandoffIdentityConfig } from "./home-handoff-client.js";
import type { HomePlacement } from "../../contract/home.js";
import { publicKeyThumbprint } from "./home/activation.js";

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

function required(name: string, feature = "OC_OIDC_PROVIDER_ENABLED=1"): string {
  const value = envStr(name, "");
  if (!value) throw new Error(`${name} is required when ${feature}`);
  return value;
}

function placement(name: string, dflt: HomePlacement): HomePlacement {
  const value = envStr(name, dflt);
  if (value !== "local" && value !== "recommended_cloud" && value !== "existing_server") {
    throw new Error(`${name} must be local, recommended_cloud, or existing_server`);
  }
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
const identityProvider = envStr("OC_IDENTITY_PROVIDER", "");
if (!new Set(["", "workos", "home_handoff"]).has(identityProvider)) {
  throw new Error("OC_IDENTITY_PROVIDER must be workos or home_handoff");
}
const identityEnabled = identityProvider === "workos";
const handoffIdentityEnabled = identityProvider === "home_handoff";
const homeEnabled = process.env.OC_HOME_ENABLED === "1";
const billingMode = process.env.OC_BILLING_PROVIDER === "preview" ? "preview" as const : "disabled" as const;
const bootstrapPublicKeyBase64 = envStr("OC_HOME_BOOTSTRAP_INSTANCE_PUBLIC_KEY_B64", "");
const bootstrapPublicKeyPem = bootstrapPublicKeyBase64
  ? Buffer.from(bootstrapPublicKeyBase64, "base64").toString("utf8")
  : null;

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
  assertionSecret: required("OC_IDENTITY_ASSERTION_SECRET", "OC_IDENTITY_PROVIDER=workos"),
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
} : null;

const handoffIdentity: HomeHandoffIdentityConfig | null = handoffIdentityEnabled ? {
  officialOrigin: required("OC_OFFICIAL_HOME_ORIGIN", "OC_IDENTITY_PROVIDER=home_handoff"),
  publicOrigin: required("OC_PRIVATE_PUBLIC_ORIGIN", "OC_IDENTITY_PROVIDER=home_handoff"),
  instanceId: required("CONTEXTOCTOPUS_INSTANCE_ID", "OC_IDENTITY_PROVIDER=home_handoff"),
  instancePublicKeyThumbprint: required(
    "CONTEXTOCTOPUS_INSTANCE_KEY_THUMBPRINT", "OC_IDENTITY_PROVIDER=home_handoff",
  ),
  verificationPublicKeyBase64: required(
    "OC_HOME_HANDOFF_VERIFY_PUBLIC_KEY_B64", "OC_IDENTITY_PROVIDER=home_handoff",
  ),
  assertionSecret: required("OC_IDENTITY_ASSERTION_SECRET", "OC_IDENTITY_PROVIDER=home_handoff"),
} : null;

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
  bootstrapInstance: envStr("OC_HOME_BOOTSTRAP_INSTANCE_ID", "") ? {
    id: envStr("OC_HOME_BOOTSTRAP_INSTANCE_ID", ""),
    name: envStr("OC_HOME_BOOTSTRAP_INSTANCE_NAME", "Private Instance"),
    placement: placement("OC_HOME_BOOTSTRAP_INSTANCE_PLACEMENT", "existing_server"),
    cockpitPath: envStr("OC_HOME_BOOTSTRAP_COCKPIT_PATH", "/cockpit"),
    version: envStr("OC_HOME_BOOTSTRAP_INSTANCE_VERSION", "") || null,
    publicKeyPem: bootstrapPublicKeyPem,
    publicKeyThumbprint: bootstrapPublicKeyPem ? publicKeyThumbprint(bootstrapPublicKeyPem) : null,
  } : null,
} : null;

export const config = {
  host: envStr("OC_PANEL_HOST", "127.0.0.1"),
  port: envNum("OC_PANEL_PORT", 8787),
  appBaseUrl: envStr("OC_APP_BASE_URL", "").replace(/\/+$/, ""),
  login,
  loginBypass,
  bypassCredential: loginBypass ? bypassCredential : "",
  identity,
  handoffIdentity,
  home,
  oidc,
  workbenchAuth,
  input: { maxInputChars: envNum("OC_PANEL_MAX_INPUT_CHARS", 4000) },
};
