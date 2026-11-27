export const cloudProviders = {
  tencent: { en: "Tencent Cloud", zh: "腾讯云", guide: "https://cloud.tencent.com/document/product/213" },
  alibaba: { en: "Alibaba Cloud", zh: "阿里云", guide: "https://help.aliyun.com/zh/ecs/" },
  baidu: { en: "Baidu AI Cloud", zh: "百度智能云", guide: "https://cloud.baidu.com/doc/BCC/index.html" },
  other: { en: "Another provider / my server", zh: "其他云商 / 自有服务器", guide: null },
};

export const cloudPlatforms = ["linux-x86_64", "linux-arm64"];
export const deploymentStages = ["prepare", "install", "reach", "claim", "connect", "maintain"];
export const deploymentFailures = [
  "download_failed", "installer_mismatch", "service_failed", "https_unreachable", "certificate_pending",
  "address_mismatch", "official_unavailable", "claim_expired", "already_owned", "client_auth",
  "update_failed", "backup_failed", "restore_failed", "catalog_changed",
];
export const journeyStorageKey = "oc.private-cloud-journey.v1";

const nonPublicIPv4 = [
  [0x00000000, 8], [0x0a000000, 8], [0x64400000, 10], [0x7f000000, 8],
  [0xa9fe0000, 16], [0xac100000, 12], [0xc0000000, 24], [0xc0000200, 24],
  [0xc0586300, 24], [0xc0a80000, 16], [0xc6120000, 15], [0xc6336400, 24],
  [0xcb007100, 24], [0xe0000000, 3],
];

export function normalizePublicHost(value) {
  if (typeof value !== "string" || value.length > 1024) throw new Error("host_invalid");
  let host = value.trim().toLowerCase().replace(/[。．｡]/g, ".").replace(/\.$/, "");
  if (!host || /[\\/:@?#%[\]\s\u0000-\u001f\u007f]/u.test(host)) throw new Error("host_invalid");
  if (/^[0-9.]+$/.test(host)) {
    const parts = host.split(".");
    if (parts.length !== 4 || parts.some((part) => !/^(?:0|[1-9][0-9]{0,2})$/.test(part) || +part > 255)) {
      throw new Error("host_invalid");
    }
    const numeric = parts.reduce((total, part) => total * 256 + Number(part), 0);
    // The two globally reachable protocol addresses are exceptions to 192.0.0/24.
    if (![0xc0000009, 0xc000000a].includes(numeric) &&
        nonPublicIPv4.some(([network, prefix]) => Math.floor(numeric / 2 ** (32 - prefix)) ===
          network / 2 ** (32 - prefix))) throw new Error("host_not_public");
    return parts.join(".");
  }
  if (!/^[\p{L}\p{N}\p{M}.-]+$/u.test(host) || host.split(".").length < 2) throw new Error("host_invalid");
  try { host = new URL(`https://${host}`).hostname; } catch { throw new Error("host_invalid"); }
  const labels = host.split(".");
  if (host.length > 253 || /^[0-9.]+$/.test(host) || /^[0-9]+$/.test(labels.at(-1)) ||
      /\.(?:local|localhost|internal)$/.test(host) ||
      !labels.every((label) => /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label))) {
    throw new Error("host_invalid");
  }
  return host;
}

export function validateCloudPlan(value) {
  if (!value || typeof value.provider !== "string" || !Object.hasOwn(cloudProviders, value.provider) || value.path !== "existing" ||
      !cloudPlatforms.includes(value.platform) || value.prepared !== true) throw new Error("prepare_required");
  return { provider: value.provider, path: "existing", platform: value.platform,
    host: normalizePublicHost(value.host), prepared: true };
}

export function shellQuote(value) {
  if (typeof value !== "string" || /[\u0000-\u001f\u007f]/u.test(value)) throw new Error("shell_value_invalid");
  return `'${value.replaceAll("'", "'\\''")}'`;
}

export function connectionLinks(host) {
  const origin = `https://${normalizePublicHost(host)}`;
  return {
    origin, health: `${origin}/health/live`, login: `${origin}/v1/auth/start`,
    client: `contextoctopus://connect?origin=${encodeURIComponent(origin)}`,
  };
}

export function reachabilityCommand(host) {
  return `curl --fail --show-error --silent --proto '=https' --tlsv1.2 --connect-timeout 10 --max-time 30 ${shellQuote(connectionLinks(host).health)}`;
}

export function restoreCommand(value, confirmed) {
  if (confirmed !== true || typeof value !== "string" || value.length > 1024 ||
      !value.startsWith("/") || !value.endsWith(".zip") ||
      !value.slice(1).split("/").every((part) => part !== "." && part !== ".." &&
        /^[\p{L}\p{N}_. '()@+-]+$/u.test(part))) throw new Error("restore_confirmation_required");
  return `sudo contextoctopus restore --archive ${shellQuote(value)} --confirm && sudo contextoctopus status`;
}

export function createJourney(plan, release, now = Date.now(), entry = "install") {
  if (!["install", "resume"].includes(entry) || !(release === null && entry === "resume") &&
      (typeof release !== "string" || !/^[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?-[a-f0-9]{12}$/.test(release))) {
    throw new Error("release_invalid");
  }
  return { schema: "oc.private-cloud-journey/1", ...validateCloudPlan(plan), release, entry,
    stage: entry === "resume" ? "reach" : "install", error: null, updatedAt: now };
}

export function advanceJourney(journey, now = Date.now()) {
  const index = deploymentStages.indexOf(journey.stage);
  if (index < 1 || index >= deploymentStages.length - 1) throw new Error("stage_invalid");
  const next = deploymentStages[index + 1];
  return { ...journey, stage: next, error: null, updatedAt: now };
}

export function readJourney(raw, now = Date.now()) {
  try {
    if (typeof raw !== "string" || raw.length > 2048) return null;
    const value = JSON.parse(raw);
    if (value.schema !== "oc.private-cloud-journey/1" ||
        !["install", "resume"].includes(value.entry) ||
        !deploymentStages.slice(1).includes(value.stage) ||
        value.entry === "resume" && value.stage === "install" ||
        !(value.error === null || deploymentFailures.includes(value.error)) ||
        !Number.isSafeInteger(value.updatedAt) || value.updatedAt > now + 60_000 ||
        value.updatedAt < now - 14 * 24 * 60 * 60 * 1000) return null;
    return { ...createJourney(value, value.release, value.updatedAt, value.entry), stage: value.stage, error: value.error };
  } catch { return null; }
}
