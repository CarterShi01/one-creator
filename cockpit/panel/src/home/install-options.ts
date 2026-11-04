import { HOME_INSTALL_OPTIONS_SCHEMA, type HomeInstallOptionsView } from "../../../contract/home.js";

const SHA256 = /^[0-9a-f]{64}$/;
const DEDICATED_RELEASE_HOST = "releases.contextoctopus.com";
const FALLBACK_RELEASE_HOST = "oc.enjoyapier.cloud";
const FALLBACK_RELEASE_PREFIX = "/releases/personal/";

export interface HomeInstallerPublication {
  readonly officialHome: string;
  readonly installerUrl: string;
  readonly installerSha256: string;
  readonly releaseUrl: string;
  readonly releaseVersion: string;
  readonly marketplaceUrl: string | null;
}

function publicHttpsUrl(value: string, label: string): string {
  let parsed: URL;
  try {
    parsed = new URL(value);
  } catch {
    throw new Error(`${label} must be an absolute public HTTPS URL`);
  }
  const hostname = parsed.hostname.toLowerCase();
  const numeric = hostname.split(".").every((part) => /^\d+$/.test(part));
  const privateName = hostname === "localhost" || hostname.endsWith(".localhost")
    || hostname.endsWith(".local") || hostname === "127.0.0.1" || hostname === "::1";
  if (parsed.protocol !== "https:" || !hostname || privateName || numeric
      || parsed.username || parsed.password || parsed.search || parsed.hash) {
    throw new Error(`${label} must be a credential-free public HTTPS URL`);
  }
  return parsed.toString().replace(/\/$/, "");
}

function shellQuote(value: string): string {
  if (/[^A-Za-z0-9_./:=@%+,-]/.test(value)) {
    throw new Error("installer arguments contain unsupported shell characters");
  }
  return value;
}

function trustedReleaseUrl(value: string): string {
  const normalized = publicHttpsUrl(value, "release URL");
  const parsed = new URL(normalized);
  const hostname = parsed.hostname.toLowerCase();
  const trusted = hostname === DEDICATED_RELEASE_HOST
    || (hostname === FALLBACK_RELEASE_HOST && parsed.pathname.startsWith(FALLBACK_RELEASE_PREFIX));
  if (!trusted) {
    throw new Error("release URL must use the dedicated host or reviewed fallback prefix");
  }
  return normalized;
}

function installerCommand(
  target: "local" | "existing-server",
  publication: HomeInstallerPublication,
): string {
  const installerUrl = shellQuote(publicHttpsUrl(publication.installerUrl, "installer URL"));
  const releaseUrl = shellQuote(trustedReleaseUrl(publication.releaseUrl));
  const officialHome = shellQuote(publicHttpsUrl(publication.officialHome, "official Home"));
  if (!SHA256.test(publication.installerSha256)) {
    throw new Error("installer SHA-256 must be 64 lowercase hexadecimal characters");
  }
  const file = "contextoctopus-installer";
  return [
    `curl --fail --show-error --silent --location --proto '=https' --tlsv1.2 -o ${file} ${installerUrl}`,
    `printf '%s  %s\\n' ${publication.installerSha256} ${file} | sha256sum --check -`,
    `chmod 700 ${file}`,
    `./${file} install --target ${target} --release-url ${releaseUrl} --official-home ${officialHome} --apply`,
  ].join(" && ");
}

/**
 * Present one stable placement contract. A URL alone never unlocks an action:
 * the local/server route requires an immutable installer checksum and release,
 * while cloud always hands authorization and billing to the provider.
 */
export function homeInstallOptions(
  publication: HomeInstallerPublication | null,
): HomeInstallOptionsView {
  const unavailable = (placement: "local" | "recommended_cloud" | "existing_server",
    delivery: "verified_installer" | "provider_marketplace",
    actionLabel: string,
    reason: string) => ({
      placement, status: "unavailable" as const, delivery,
      action_label: actionLabel, action_url: null, command: null,
      release_version: null,
      reason,
    });
  if (!publication) {
    const reason = "The signed Personal installer is finishing public availability checks. Installation will appear here when it is ready.";
    return {
      schema: HOME_INSTALL_OPTIONS_SCHEMA,
      options: [
        unavailable("local", "verified_installer", "Copy verified install command", reason),
        unavailable("recommended_cloud", "provider_marketplace", "Continue to cloud provider", reason),
        unavailable("existing_server", "verified_installer", "Copy verified install command", reason),
      ],
    };
  }
  const releaseVersion = publication.releaseVersion.trim();
  if (!releaseVersion || releaseVersion.length > 80) throw new Error("release version is invalid");
  const localCommand = installerCommand("local", publication);
  const serverCommand = installerCommand("existing-server", publication);
  const marketplace = publication.marketplaceUrl
    ? publicHttpsUrl(publication.marketplaceUrl, "marketplace URL") : null;
  const cloud = marketplace ? {
    placement: "recommended_cloud" as const,
    status: "available" as const,
    delivery: "provider_marketplace" as const,
    action_label: "Continue to cloud provider",
    action_url: marketplace,
    command: null,
    release_version: releaseVersion,
    reason: null,
  } : unavailable(
    "recommended_cloud",
    "provider_marketplace",
    "Continue to cloud provider",
    "The recommended-cloud image is completing provider review. You can install on this computer or an existing server now.",
  );
  return {
    schema: HOME_INSTALL_OPTIONS_SCHEMA,
    options: [
      {
        placement: "local", status: "available", delivery: "verified_installer",
        action_label: "Copy verified install command", action_url: null,
        command: localCommand, release_version: releaseVersion, reason: null,
      },
      cloud,
      {
        placement: "existing_server", status: "available", delivery: "verified_installer",
        action_label: "Copy verified install command", action_url: null,
        command: serverCommand, release_version: releaseVersion, reason: null,
      },
    ],
  };
}
