/**
 * The public, credential-free Agent setup contract (`GET /api/setup`).
 *
 * An Agent connects to OC over MCP and, to take work, claims Tasks under a
 * lease (the `dispatch` section). OC never installs, starts or manages an
 * Agent session. Fields of older servers (`provider`, `consent.host`,
 * `agents[].managed_entry`, a `managed` capability tier, `management`) are
 * tolerated and dropped; they never reach the page.
 */

export type CapabilityTier = "connected" | "notified";
export type WakeLevel = "resident" | "events" | "provider" | "channel" | "session" | "heartbeat" | "human";

export interface AgentWake {
  levels: WakeLevel[];
  default: WakeLevel;
  source: string;
  verified: boolean;
}

export interface AgentDispatchContract {
  role: string;
  tools: Record<string, string>;
  wake_levels: Array<{ id: WakeLevel; meaning: string }>;
  steps: string[];
  heartbeat: {
    suggested_minutes: number;
    choices: Array<{ id: string; minutes: number; meaning: string }>;
    /** Contains the literal `{agent}` placeholder. */
    instruction: string;
    cost_notice: string;
  };
  one_tap: { instruction: string };
}

/**
 * OC Autopilot (ADR 0155): a separate product, only for automating Agents,
 * installed on the machine where Code Agents run. Downloaded from the official
 * site, never from this OC. `install_command` contains the literal `{token}`:
 * a one-time code a signed-in person gets from `registration_path`.
 */
export interface AutopilotSetup {
  product: "OC Autopilot";
  label: string;
  meaning: string;
  install_url: string | null;
  install_command: string | null;
  registration_path: string;
  connect_command: string;
  project_command: string;
  requirements: string[];
  agents: Array<{ id: string; label: string }>;
}

/** One Agent whose own MCP sign-in is known: the two lines a person runs. */
export interface DirectMcpClient {
  id: "claude" | "codex";
  label: string;
  connection_name: "oc";
  add_command: string;
  login_command: string;
  completion: string;
}

/** The Tool an Agent calls once after connecting so the person sees it by kind and wake level. */
export const REGISTER_AGENT_TOOL = "work/claim/register-agent";

/**
 * How an Agent connects: one MCP endpoint and one browser consent. It needs no
 * OC Client, no local OC and no control channel. `clients` lists the Agents
 * whose commands are known; any other MCP-capable Agent follows `generic`.
 */
export interface DirectMcpSetup {
  schema: "oc.direct-mcp-setup/1";
  endpoint: string;
  transport: "streamable-http";
  authorization: "oauth-authorization-code-pkce";
  browser_confirmation: true;
  clients: DirectMcpClient[];
  /** Absent from servers that listed only Codex. */
  generic?: string;
  after_connect?: { tool: typeof REGISTER_AGENT_TOOL; instruction: string };
}

/** The whole of connecting, in order. Absent from older servers. */
export interface AgentConnectSteps {
  preferred: "direct_mcp";
  summary: string;
  steps: string[];
  not_needed: string[];
}

/** Anonymous software instructions; never an admission or workload credential. */
export interface AgentSetupContract {
  schema_version: "oc.agent-setup/1";
  product: "ContextOctopus";
  oc_origin: string;
  setup_url: string;
  contract_url: string;
  /**
   * The optional OC command-line Client, for Agents that cannot do MCP OAuth
   * themselves. `not_offered` is a complete OC, not a fault; `unavailable`
   * means it was published but cannot be verified.
   */
  software: {
    state: "available" | "unavailable" | "not_offered";
    source: "selected_oc";
    version: string | null;
    verification: "signed_or_pinned_release";
    reason: string | null;
  };
  connect?: AgentConnectSteps;
  direct_mcp?: DirectMcpSetup;
  capability_tiers?: Array<{ id: CapabilityTier; rank: 1 | 2; meaning: string }>;
  entry_targets?: Array<{
    id: string;
    label: string;
    default_install_tier: CapabilityTier;
    available_tiers: CapabilityTier[];
    connection: { state: "supported"; mode: "mcp-oauth"; template: string };
    notification: {
      state: "supported" | "conditional" | "unsupported";
      mode: "provider-message" | "webhook-trigger" | "next-activity-hook" | "none";
      adapter: string | null;
      delivery_semantics: string;
      requires: string[];
    };
    wake?: AgentWake;
  }>;
  dispatch?: AgentDispatchContract;
  autopilot?: AutopilotSetup;
  /** Commands of the optional Client; empty unless `software.state` is `available`. */
  platforms: Array<{
    platform: "linux" | "macos" | "windows";
    entrance_url: string;
    readme_url: string;
    bootstrap_command: string;
    enrollment_command: string;
    requirements: string[];
  }>;
  agents: Array<{
    name: string;
    label: string;
    mcp: "supported";
    native_daily_sessions: "unsupported" | "unverified";
    wake?: AgentWake;
  }>;
  consent: { mcp: { required: true; scope: string } };
  authorization: {
    authority: "selected_oc";
    request_path: "/v1/account/device-authorizations";
    exchange_path: "/v1/account/device-authorizations/exchange";
    browser_path: "/link";
    continuation: "one_time_code_to_requesting_agent";
  };
  limitations: string[];
}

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

function invalid(): never { throw new Error("invalid_setup_contract"); }

function directMcp(value: unknown, origin: string): DirectMcpSetup | undefined {
  if (value === undefined) return undefined;
  const row = object(value);
  const endpoint = `${origin}/mcp`;
  if (row.schema !== "oc.direct-mcp-setup/1" || row.endpoint !== endpoint
      || row.transport !== "streamable-http"
      || row.authorization !== "oauth-authorization-code-pkce"
      || row.browser_confirmation !== true || !Array.isArray(row.clients)
      || row.clients.length < 1 || row.clients.length > 4) invalid();
  // Only the exact commands for this endpoint are accepted: a page never shows
  // a command a server made up.
  const known: Record<DirectMcpClient["id"], { label: string; add: string; login: string }> = {
    claude: { label: "Claude Code", add: `claude mcp add --transport http oc ${endpoint}`, login: "/mcp" },
    codex: { label: "Codex", add: `codex mcp add oc --url ${endpoint}`, login: "codex mcp login oc" },
  };
  const clients = (row.clients as unknown[]).map((item) => {
    const client = object(item);
    const expected = known[client.id as DirectMcpClient["id"]];
    if (!expected || client.label !== expected.label || client.connection_name !== "oc"
        || client.add_command !== expected.add || client.login_command !== expected.login) invalid();
    return { id: client.id as DirectMcpClient["id"], label: expected.label, connection_name: "oc" as const,
      add_command: expected.add, login_command: expected.login, completion: text(client.completion, 300) };
  });
  if (new Set(clients.map((client) => client.id)).size !== clients.length) invalid();
  const after = row.after_connect === undefined ? undefined : object(row.after_connect);
  if (after && after.tool !== REGISTER_AGENT_TOOL) invalid();
  return {
    schema: "oc.direct-mcp-setup/1", endpoint, transport: "streamable-http",
    authorization: "oauth-authorization-code-pkce", browser_confirmation: true, clients,
    ...(row.generic === undefined ? {} : { generic: text(row.generic, 400) }),
    ...(after ? { after_connect: { tool: REGISTER_AGENT_TOOL, instruction: text(after.instruction, 600) } } : {}),
  };
}

function connectSteps(value: unknown): AgentConnectSteps | undefined {
  if (value === undefined) return undefined;
  const row = object(value);
  if (row.preferred !== "direct_mcp" || !Array.isArray(row.steps) || row.steps.length < 1 || row.steps.length > 6
      || !Array.isArray(row.not_needed) || row.not_needed.length > 8) invalid();
  return {
    preferred: "direct_mcp", summary: text(row.summary, 400),
    steps: (row.steps as unknown[]).map((step) => text(step, 400)),
    not_needed: (row.not_needed as unknown[]).map((item) => text(item, 80)),
  };
}

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) invalid();
  return value as Record<string, unknown>;
}

function text(value: unknown, maximum = 2048): string {
  if (typeof value !== "string" || !value || value.length > maximum || /[\x00-\x1f\x7f]/.test(value)) invalid();
  return value;
}

function nullableText(value: unknown): string | null { return value === null ? null : text(value); }
function command(value: unknown, entrance: string): string | null {
  const result = nullableText(value);
  for (const match of result?.matchAll(/[a-z][a-z0-9+.-]*:\/\/[^\s'"`<>]+/gi) ?? []) {
    if (match[0] !== entrance) invalid();
  }
  return result;
}
function texts(value: unknown, maximum = 16): string[] {
  if (!Array.isArray(value) || value.length > maximum) invalid();
  return value.map((item) => text(item));
}

/** `managed` is a retired tier: accepted from older servers in its old position, then dropped. */
const tierOrder = ["connected", "notified", "managed"] as const;
type AnyTier = typeof tierOrder[number];
function anyTier(value: unknown): AnyTier {
  if (!tierOrder.includes(value as AnyTier)) invalid();
  return value as AnyTier;
}
function liveTier(value: unknown): CapabilityTier {
  const tier = anyTier(value);
  if (tier === "managed") invalid();
  return tier;
}

const wakeLevels = ["resident", "events", "provider", "channel", "session", "heartbeat", "human"] as const;
function wakeLevel(value: unknown): WakeLevel {
  if (!wakeLevels.includes(value as WakeLevel)) invalid();
  return value as WakeLevel;
}

function wake(value: unknown): AgentWake | undefined {
  if (value === undefined) return undefined;
  const row = object(value);
  if (!Array.isArray(row.levels) || !row.levels.length || row.levels.length > wakeLevels.length) invalid();
  const levels = row.levels.map(wakeLevel);
  const selected = wakeLevel(row.default);
  if (!levels.includes(selected) || typeof row.verified !== "boolean") invalid();
  return { levels, default: selected, source: text(row.source, 64), verified: row.verified };
}

function autopilot(value: unknown): AutopilotSetup | undefined {
  if (value === undefined) return undefined;
  const row = object(value);
  if (row.product !== "OC Autopilot") invalid();
  const optional = (item: unknown) => (item === null || item === undefined ? null : text(item, 600));
  const installCommand = optional(row.install_command);
  if (installCommand && !installCommand.includes("{token}")) invalid();
  if (!Array.isArray(row.agents) || row.agents.length > 32) invalid();
  return {
    product: "OC Autopilot", label: text(row.label, 80), meaning: text(row.meaning, 600),
    install_url: optional(row.install_url), install_command: installCommand,
    registration_path: text(row.registration_path, 200),
    connect_command: text(row.connect_command, 600), project_command: text(row.project_command, 200),
    requirements: texts(row.requirements, 8).map((item) => text(item, 200)),
    agents: row.agents.map((item) => {
      const agent = object(item);
      const id = text(agent.id, 64);
      if (!/^[a-z][a-z0-9-]*$/.test(id)) invalid();
      return { id, label: text(agent.label, 80) };
    }),
  };
}

function dispatch(value: unknown): AgentDispatchContract | undefined {
  if (value === undefined) return undefined;
  const row = object(value);
  const tools = object(row.tools);
  const toolNames: Record<string, string> = {};
  for (const [key, tool] of Object.entries(tools).slice(0, 16)) {
    if (!/^[a-z][a-z0-9_-]{0,31}$/.test(key)) invalid();
    toolNames[key] = text(tool, 128);
  }
  if (!Array.isArray(row.wake_levels) || row.wake_levels.length > wakeLevels.length) invalid();
  const heartbeat = object(row.heartbeat);
  const suggested = heartbeat.suggested_minutes;
  if (!Number.isInteger(suggested) || (suggested as number) < 1 || (suggested as number) > 10_080) invalid();
  if (!Array.isArray(heartbeat.choices) || heartbeat.choices.length > 8) invalid();
  const instruction = text(heartbeat.instruction, 1000);
  if (!instruction.includes("{agent}")) invalid();
  return {
    role: text(row.role, 128),
    tools: toolNames,
    wake_levels: row.wake_levels.map((item) => {
      const level = object(item);
      return { id: wakeLevel(level.id), meaning: text(level.meaning, 240) };
    }),
    steps: texts(row.steps, 12).map((step) => text(step, 600)),
    heartbeat: {
      suggested_minutes: suggested as number,
      choices: heartbeat.choices.map((item) => {
        const choice = object(item);
        const minutes = choice.minutes;
        if (!Number.isInteger(minutes) || (minutes as number) < 1 || (minutes as number) > 10_080) invalid();
        return { id: text(choice.id, 32), minutes: minutes as number, meaning: text(choice.meaning, 240) };
      }),
      instruction,
      cost_notice: text(heartbeat.cost_notice, 400),
    },
    one_tap: { instruction: text(object(row.one_tap).instruction, 1000) },
  };
}

/** Project only the bounded public contract; upstream cookies and unknown fields never escape. */
export function validateAgentSetup(value: unknown, origin: string): AgentSetupContract {
  const row = object(value);
  if (setupOrigin(origin) !== origin || !["oc.agent-setup/1", "oc.agent-setup/2"].includes(String(row.schema_version)) || row.product !== "ContextOctopus"
      || row.oc_origin !== origin || row.setup_url !== `${origin}/setup`
      || row.contract_url !== `${origin}/api/setup`) invalid();
  const software = object(row.software);
  if (!["available", "unavailable", "not_offered"].includes(String(software.state))
      || software.source !== "selected_oc" || software.verification !== "signed_or_pinned_release") {
    invalid();
  }
  const state = software.state as AgentSetupContract["software"]["state"];
  const available = state === "available";
  const version = software.version === null ? null : text(software.version, 80);
  const reason = nullableText(software.reason);
  if (available ? !version || reason !== null : !reason) invalid();
  // The optional Client's commands exist only when it can be installed. Older
  // servers sent three rows of nulls for an unpublished Client; those rows
  // carry nothing and are dropped.
  if (!Array.isArray(row.platforms) || (available ? row.platforms.length !== 3 : ![0, 3].includes(row.platforms.length))) invalid();
  const platforms = (row.platforms as unknown[]).map((item) => {
    const platform = object(item);
    if (!["linux", "macos", "windows"].includes(String(platform.platform))) invalid();
    const entrance = `${origin}/${platform.platform === "windows" ? "oc.ps1" : "oc"}`;
    if (platform.entrance_url !== entrance || platform.readme_url !== `${origin}/setup`) invalid();
    const bootstrap = command(platform.bootstrap_command, entrance);
    const enrollment = command(platform.enrollment_command, entrance);
    if (available ? !bootstrap || !enrollment : bootstrap !== null || enrollment !== null) invalid();
    return {
      platform: platform.platform as "linux" | "macos" | "windows",
      entrance_url: entrance, readme_url: `${origin}/setup`,
      bootstrap_command: bootstrap ?? "", enrollment_command: enrollment ?? "",
      requirements: texts(platform.requirements),
    };
  }).filter(() => available);
  if (available && new Set(platforms.map((item) => item.platform)).size !== 3) invalid();
  if (!Array.isArray(row.agents) || row.agents.length > 16) invalid();
  const agents = row.agents.map((item) => {
    const agent = object(item);
    const name = text(agent.name, 64);
    // Servers since the Omnigent removal no longer send native_daily_sessions.
    const daily = agent.native_daily_sessions ?? "unverified";
    if (!/^[a-z][a-z0-9_-]*$/.test(name) || agent.mcp !== "supported"
        || !["unsupported", "unverified"].includes(String(daily))) {
      invalid();
    }
    const agentWake = wake(agent.wake);
    return {
      name, label: text(agent.label, 128), mcp: "supported" as const,
      native_daily_sessions: daily as "unsupported" | "unverified",
      ...(agentWake ? { wake: agentWake } : {}),
    };
  });
  const capabilityTiers = row.capability_tiers === undefined ? [] : (() => {
    if (!Array.isArray(row.capability_tiers) || row.capability_tiers.length < 1 || row.capability_tiers.length > 3) invalid();
    const result = row.capability_tiers.map((item, index) => {
      const value = object(item);
      const id = anyTier(value.id);
      if (id !== tierOrder[index] || value.rank !== index + 1) invalid();
      return { id, rank: index + 1, meaning: text(value.meaning, 240) };
    });
    return result.flatMap((tier) => tier.id === "managed" ? []
      : [{ id: tier.id, rank: tier.rank as 1 | 2, meaning: tier.meaning }]);
  })();
  const entryTargets = row.entry_targets === undefined ? [] : (() => {
    if (!Array.isArray(row.entry_targets) || row.entry_targets.length > 32) invalid();
    const ids = new Set<string>();
    return row.entry_targets.map((item) => {
      const value = object(item);
      const id = text(value.id, 64);
      if (!/^[a-z][a-z0-9-]*$/.test(id) || ids.has(id)) invalid();
      ids.add(id);
      if (!Array.isArray(value.available_tiers) || value.available_tiers.length < 1 || value.available_tiers.length > 3) {
        invalid();
      }
      const listed = value.available_tiers.map(anyTier);
      if (listed[0] !== "connected" || listed.some((name, index) => tierOrder.indexOf(name) !== index)) invalid();
      const availableTiers = listed.filter((name): name is CapabilityTier => name !== "managed");
      const defaultInstallTier = liveTier(value.default_install_tier);
      if (!availableTiers.includes(defaultInstallTier)) invalid();
      const connection = object(value.connection);
      if (connection.state !== "supported" || connection.mode !== "mcp-oauth") invalid();
      const template = text(connection.template, 240);
      if (template.startsWith("/") || template.includes("..") || template.includes("\\")) invalid();
      const notification = object(value.notification);
      const notificationState = String(notification.state);
      const notificationMode = String(notification.mode);
      if (!["supported", "conditional", "unsupported"].includes(notificationState)
          || !["provider-message", "webhook-trigger", "next-activity-hook", "none"].includes(notificationMode)) {
        invalid();
      }
      const adapter = notification.adapter === null ? null : text(notification.adapter, 64);
      const requires = texts(notification.requires);
      const notificationAvailable = notificationState !== "unsupported";
      if (notificationAvailable
          ? notificationMode === "none" || adapter === null || !availableTiers.includes("notified")
          : notificationMode !== "none" || adapter !== null || availableTiers.includes("notified")) {
        invalid();
      }
      const targetWake = wake(value.wake);
      return {
        id, label: text(value.label, 100), default_install_tier: defaultInstallTier,
        available_tiers: availableTiers,
        connection: { state: "supported" as const, mode: "mcp-oauth" as const, template },
        notification: {
          state: notificationState as "supported" | "conditional" | "unsupported",
          mode: notificationMode as "provider-message" | "webhook-trigger" | "next-activity-hook" | "none",
          adapter, delivery_semantics: text(notification.delivery_semantics, 240), requires,
        },
        ...(targetWake ? { wake: targetWake } : {}),
      };
    });
  })();
  const dispatchContract = dispatch(row.dispatch);
  const autopilotSetup = autopilot(row.autopilot);
  const directMcpSetup = directMcp(row.direct_mcp, origin);
  const connect = connectSteps(row.connect);
  const consent = object(row.consent);
  const mcp = object(consent.mcp);
  const authorization = object(row.authorization);
  if (mcp.required !== true
      || authorization.authority !== "selected_oc"
      || authorization.request_path !== "/v1/account/device-authorizations"
      || authorization.exchange_path !== "/v1/account/device-authorizations/exchange"
      || authorization.browser_path !== "/link"
      || authorization.continuation !== "one_time_code_to_requesting_agent") {
    invalid();
  }
  return {
    schema_version: "oc.agent-setup/1", product: "ContextOctopus", oc_origin: origin,
    setup_url: `${origin}/setup`, contract_url: `${origin}/api/setup`,
    software: { state, source: "selected_oc",
      verification: "signed_or_pinned_release", version, reason },
    ...(connect ? { connect } : {}),
    ...(directMcpSetup ? { direct_mcp: directMcpSetup } : {}),
    platforms, agents, capability_tiers: capabilityTiers, entry_targets: entryTargets,
    ...(dispatchContract ? { dispatch: dispatchContract } : {}),
    ...(autopilotSetup ? { autopilot: autopilotSetup } : {}),
    consent: { mcp: { required: true, scope: text(mcp.scope) } },
    authorization: { authority: "selected_oc", request_path: "/v1/account/device-authorizations",
      exchange_path: "/v1/account/device-authorizations/exchange", browser_path: "/link",
      continuation: "one_time_code_to_requesting_agent" },
    limitations: texts(row.limitations),
  };
}
