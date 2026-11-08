import type { AgentSetupContract } from "./runtime-onboarding.js";

export function setupOrigin(value: string): string | null {
  try {
    if (!value || value.length > 2048 || /[\s\\\x00-\x1f\x7f]/.test(value)
        || !/^https?:\/\/[^/?#]+\/?$/.test(value)) return null;
    const url = new URL(value);
    const loopback = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
    if (url.protocol !== "https:" && !(url.protocol === "http:" && loopback)) return null;
    if (url.username || url.password || url.search || url.hash || url.pathname !== "/") return null;
    return url.origin;
  } catch { return null; }
}

function providerAddress(value: string): string | null {
  try {
    if (/[\s\\\x00-\x1f\x7f]/.test(value)) return null;
    const url = new URL(value);
    if (!setupOrigin(url.origin) || url.username || url.password || url.search || url.hash
        || value.split("/").includes("..")) return null;
    return url.href.replace(/\/+$/, "");
  } catch { return null; }
}

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("invalid_setup_contract");
  return value as Record<string, unknown>;
}

function text(value: unknown, maximum = 2048): string {
  if (typeof value !== "string" || !value || value.length > maximum || /[\x00-\x1f\x7f]/.test(value)) {
    throw new Error("invalid_setup_contract");
  }
  return value;
}

function nullableText(value: unknown): string | null { return value === null ? null : text(value); }
function command(value: unknown, entrance: string): string | null {
  const result = nullableText(value);
  for (const match of result?.matchAll(/[a-z][a-z0-9+.-]*:\/\/[^\s'"`<>]+/gi) ?? []) {
    if (match[0] !== entrance) throw new Error("invalid_setup_contract");
  }
  return result;
}
function texts(value: unknown): string[] {
  if (!Array.isArray(value) || value.length > 16) throw new Error("invalid_setup_contract");
  return value.map((item) => text(item));
}

const tierNames = ["connected", "notified", "managed"] as const;
type CapabilityTier = typeof tierNames[number];
function tier(value: unknown): CapabilityTier {
  if (!tierNames.includes(value as CapabilityTier)) throw new Error("invalid_setup_contract");
  return value as CapabilityTier;
}

/** Project only the bounded public contract; upstream cookies and unknown fields never escape. */
export function validateAgentSetup(value: unknown, origin: string): AgentSetupContract {
  const row = object(value);
  if (setupOrigin(origin) !== origin || row.schema_version !== "oc.agent-setup/1" || row.product !== "ContextOctopus"
      || row.oc_origin !== origin || row.setup_url !== `${origin}/setup`
      || row.contract_url !== `${origin}/api/setup`) throw new Error("invalid_setup_contract");
  const software = object(row.software);
  if (!["available", "unavailable"].includes(String(software.state))
      || software.source !== "selected_oc" || software.verification !== "signed_or_pinned_release") {
    throw new Error("invalid_setup_contract");
  }
  const available = software.state === "available";
  const version = software.version === null ? null : text(software.version, 80);
  const reason = nullableText(software.reason);
  if (available ? !version || reason !== null : !reason) throw new Error("invalid_setup_contract");
  const provider = object(row.provider);
  const providerOrigin = provider.server_url === null ? null : providerAddress(text(provider.server_url));
  if (provider.state === "available" ? !providerOrigin : provider.state !== "unavailable" || providerOrigin !== null) {
    throw new Error("invalid_setup_contract");
  }
  if (!Array.isArray(row.platforms) || row.platforms.length !== 3) throw new Error("invalid_setup_contract");
  const platforms = row.platforms.map((item) => {
    const platform = object(item);
    if (!["linux", "macos", "windows"].includes(String(platform.platform))) throw new Error("invalid_setup_contract");
    const entrance = `${origin}/${platform.platform === "windows" ? "oc.ps1" : "oc"}`;
    if (platform.entrance_url !== entrance || platform.readme_url !== `${origin}/setup`) {
      throw new Error("invalid_setup_contract");
    }
    const bootstrap = command(platform.bootstrap_command, entrance);
    const enrollment = command(platform.enrollment_command, entrance);
    if (available ? !bootstrap || !enrollment : bootstrap !== null || enrollment !== null) {
      throw new Error("invalid_setup_contract");
    }
    return {
      platform: platform.platform as "linux" | "macos" | "windows",
      entrance_url: entrance, readme_url: `${origin}/setup`,
      bootstrap_command: bootstrap, enrollment_command: enrollment,
      requirements: texts(platform.requirements),
    };
  });
  if (new Set(platforms.map((item) => item.platform)).size !== 3) throw new Error("invalid_setup_contract");
  if (!Array.isArray(row.agents) || row.agents.length > 16) throw new Error("invalid_setup_contract");
  const agents = row.agents.map((item) => {
    const agent = object(item);
    const name = text(agent.name, 64);
    if (!/^[a-z][a-z0-9_-]*$/.test(name) || agent.mcp !== "supported"
        || !["unsupported", "unverified"].includes(String(agent.native_daily_sessions))) {
      throw new Error("invalid_setup_contract");
    }
    const capabilityTier = agent.capability_tier === undefined ? undefined : tier(agent.capability_tier);
    return {
      name, label: text(agent.label, 128), mcp: "supported" as const,
      managed_entry: nullableText(agent.managed_entry),
      native_daily_sessions: agent.native_daily_sessions as "unsupported" | "unverified",
      ...(capabilityTier ? { capability_tier: capabilityTier } : {}),
    };
  });
  const capabilityTiers = row.capability_tiers === undefined ? [] : (() => {
    if (!Array.isArray(row.capability_tiers) || row.capability_tiers.length !== 3) throw new Error("invalid_setup_contract");
    const result = row.capability_tiers.map((item, index) => {
      const value = object(item);
      const id = tier(value.id);
      const rank = value.rank;
      if (id !== tierNames[index] || rank !== index + 1) throw new Error("invalid_setup_contract");
      return { id, rank: rank as 1 | 2 | 3, meaning: text(value.meaning, 240) };
    });
    return result;
  })();
  const entryTargets = row.entry_targets === undefined ? [] : (() => {
    if (!Array.isArray(row.entry_targets) || row.entry_targets.length > 32) throw new Error("invalid_setup_contract");
    const ids = new Set<string>();
    return row.entry_targets.map((item) => {
      const value = object(item);
      const id = text(value.id, 64);
      if (!/^[a-z][a-z0-9-]*$/.test(id) || ids.has(id)) throw new Error("invalid_setup_contract");
      ids.add(id);
      if (!Array.isArray(value.available_tiers) || value.available_tiers.length < 1 || value.available_tiers.length > 3) {
        throw new Error("invalid_setup_contract");
      }
      const availableTiers = value.available_tiers.map(tier);
      if (availableTiers[0] !== "connected" || availableTiers.some((name, index) => tierNames.indexOf(name) !== index)) {
        throw new Error("invalid_setup_contract");
      }
      const defaultInstallTier = tier(value.default_install_tier);
      if (!availableTiers.includes(defaultInstallTier)) throw new Error("invalid_setup_contract");
      const connection = object(value.connection);
      if (connection.state !== "supported" || connection.mode !== "mcp-oauth") throw new Error("invalid_setup_contract");
      const template = text(connection.template, 240);
      if (template.startsWith("/") || template.includes("..") || template.includes("\\")) throw new Error("invalid_setup_contract");
      const notification = object(value.notification);
      const notificationState = String(notification.state);
      const notificationMode = String(notification.mode);
      if (!["supported", "conditional", "unsupported"].includes(notificationState)
          || !["provider-message", "webhook-trigger", "next-activity-hook", "none"].includes(notificationMode)) {
        throw new Error("invalid_setup_contract");
      }
      const adapter = notification.adapter === null ? null : text(notification.adapter, 64);
      const requires = texts(notification.requires);
      const notificationAvailable = notificationState !== "unsupported";
      if (notificationAvailable
          ? notificationMode === "none" || adapter === null || !availableTiers.includes("notified")
          : notificationMode !== "none" || adapter !== null || availableTiers.includes("notified")) {
        throw new Error("invalid_setup_contract");
      }
      const management = object(value.management);
      if (!["supported", "unsupported"].includes(String(management.state))) throw new Error("invalid_setup_contract");
      const reason = management.reason === undefined ? undefined : text(management.reason, 240);
      if ((management.state === "supported") !== availableTiers.includes("managed")
          || (management.state === "unsupported" && !reason)) throw new Error("invalid_setup_contract");
      return {
        id, label: text(value.label, 100), default_install_tier: defaultInstallTier,
        available_tiers: availableTiers,
        connection: { state: "supported" as const, mode: "mcp-oauth" as const, template },
        notification: {
          state: notificationState as "supported" | "conditional" | "unsupported",
          mode: notificationMode as "provider-message" | "webhook-trigger" | "next-activity-hook" | "none",
          adapter, delivery_semantics: text(notification.delivery_semantics, 240), requires,
        },
        management: { state: management.state as "supported" | "unsupported", ...(reason ? { reason } : {}) },
      };
    });
  })();
  const consent = object(row.consent);
  const mcp = object(consent.mcp);
  const host = object(consent.host);
  const authorization = object(row.authorization);
  if (mcp.required !== true || host.required !== true || host.optional !== true
      || authorization.authority !== "selected_oc"
      || authorization.request_path !== "/v1/account/device-authorizations"
      || authorization.exchange_path !== "/v1/account/device-authorizations/exchange"
      || authorization.browser_path !== "/link"
      || authorization.continuation !== "one_time_code_to_requesting_agent") {
    throw new Error("invalid_setup_contract");
  }
  return {
    schema_version: "oc.agent-setup/1", product: "ContextOctopus", oc_origin: origin,
    setup_url: `${origin}/setup`, contract_url: `${origin}/api/setup`,
    software: { state: available ? "available" : "unavailable", source: "selected_oc",
      verification: "signed_or_pinned_release", version, reason },
    provider: { state: provider.state as "available" | "unavailable", server_url: providerOrigin },
    platforms, agents, capability_tiers: capabilityTiers, entry_targets: entryTargets,
    consent: { mcp: { required: true, scope: text(mcp.scope) },
      host: { required: true, optional: true, scope: text(host.scope) } },
    authorization: { authority: "selected_oc", request_path: "/v1/account/device-authorizations",
      exchange_path: "/v1/account/device-authorizations/exchange", browser_path: "/link",
      continuation: "one_time_code_to_requesting_agent" },
    limitations: texts(row.limitations),
  };
}
