/**
 * The public, credential-free Agent setup contract (`GET /api/setup`).
 *
 * An Agent connects to OC over MCP. It takes work when its person tells it to,
 * claiming a Task under a lease (the `dispatch` section). OC never installs,
 * starts, wakes or manages an Agent session. What older servers sent about
 * waking an Agent (wake levels, a heartbeat, capability tiers, per-application
 * entry targets) and their retired fields (`provider`, `consent.host`,
 * `agents[].managed_entry`, `management`) are tolerated and dropped; they
 * never reach the page.
 */

/** The Tools for holding a Task, and when an Agent uses them. */
export interface AgentDispatchContract {
  role: string;
  tools: Record<string, string>;
  /** Absent from older servers, which described ways for an Agent to wake itself. */
  when?: string;
  instruction?: string;
}

/**
 * Hosting (托管): the OC application on the computer where the person's Agents
 * are signed in takes hosted Tasks and starts those Agents. On a desktop it is
 * part of the application; a computer without a desktop installs the same
 * component with `install_command`, which contains the literal `{token}`: a
 * one-time code a signed-in person gets from `registration_path`.
 */
export interface HostingSetup {
  schema: "oc.hosting-setup/1";
  label: string;
  meaning: string;
  install_url: string | null;
  install_command: string | null;
  registration_path: string;
  connect_command: string;
  project_command: string;
  requirements: string[];
  agents: Array<{ id: string; label: string }>;
  agent: "hosting";
  wake: "hosted";
}

/** What an Agent that keeps watch as the person's router (中控) does in addition. */
export interface RouterSetup {
  schema: "oc.router-setup/1";
  role: string;
  first: string;
  every_seconds: number;
  recurring: string;
  agents: Array<{ id: string; label: string; recipe: string }>;
}

/** One row of the Agent directory, as pages render it. Pages never branch on `id`. */
export interface DirectoryAgent {
  id: string;
  name: string;
  verified: boolean;
  roles: Array<"hosting" | "router">;
  connect: { lines: string[]; then: string } | null;
  hosting: { install_hint: string; login_hint: string } | null;
  resident: { schedule_recipe: string; wake?: string } | null;
}

/** One Agent whose own MCP sign-in is known: the lines a person runs, then what they do. */
export interface DirectMcpClient {
  /** A directory id, e.g. claude, codex, openclaw, hermes. */
  id: string;
  label: string;
  connection_name: "oc";
  /** "" when the Agent is connected by editing its own configuration (see `then`). */
  add_command: string;
  login_command: string;
  /** What a person runs in a terminal; may be empty. */
  lines: string[];
  /** What the person does next, in the words every OC page shows. */
  then: string;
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
  /** The sentence a person gives any other MCP Agent; the server's words (agent-setup/3). */
  instruction: string;
}

/** The whole of connecting, in order. Absent from older servers. */
export interface AgentConnectSteps {
  preferred: "direct_mcp";
  summary: string;
  steps: string[];
  not_needed: string[];
}

/**
 * Anonymous connect instructions; never an admission or workload credential.
 * The optional command-line Client's `software`, `platforms`, enroll commands
 * and `authorization` (sent by servers before agent-setup/3) are dropped, as
 * are the retired separate-product hosting section and `direct_mcp.after_connect`
 * (the person names the Agent's kind and role on the consent page since /4).
 */
export interface AgentSetupContract {
  schema_version: "oc.agent-setup/1";
  product: "ContextOctopus";
  oc_origin: string;
  setup_url: string;
  contract_url: string;
  connect?: AgentConnectSteps;
  direct_mcp?: DirectMcpSetup;
  dispatch?: AgentDispatchContract;
  hosting?: HostingSetup;
  router?: RouterSetup;
  directory?: DirectoryAgent[];
  agents: Array<{ name: string; label: string; mcp: "supported" }>;
  consent: { mcp: { required: true; scope: string } };
  limitations: string[];
}

/** The sentence older servers did not send; built from the same two facts. */
function fallbackInstruction(origin: string): string {
  return `请把你自己接入我的 OC：把 ${origin}/mcp 添加为名为 oc 的 MCP 服务（streamable-http），`
    + "然后发起它的 MCP 登录，我会在浏览器里同意一次，并在同意页选好你是哪个 Agent。"
    + `不要向我要密码或 token；做不到的步骤如实告诉我。完整说明在 ${origin}/setup 。`;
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
      || row.clients.length < 1 || row.clients.length > 16) invalid();
  // A page never shows a command a server made up for another OC: the first
  // line must add exactly this endpoint, and the named commands must be lines.
  const clients = (row.clients as unknown[]).map((item) => {
    const client = object(item);
    const id = text(client.id, 64);
    if (!/^[a-z][a-z0-9-]*$/.test(id) || client.connection_name !== "oc") invalid();
    const add = optionalText(client.add_command, 600);
    const login = optionalText(client.login_command, 300);
    // Servers before agent-setup/3 sent only the two commands; the lines are those.
    const lines = client.lines === undefined
      ? [add, login].filter((line) => line && line !== "/mcp")
      : texts(client.lines, 4).map((line) => text(line, 600));
    if (lines.length && !lines[0]!.includes(endpoint)) invalid();
    if (add !== (lines[0] ?? "")) invalid();
    if (login && login !== "/mcp" && !lines.includes(login)) invalid();
    const then = client.then === undefined
      ? (login === "/mcp" ? "然后在 Agent 里输入 /mcp，选择 oc，在浏览器里同意一次。" : "在浏览器里同意一次。")
      : text(client.then, 400);
    return { id, label: text(client.label, 80), connection_name: "oc" as const,
      add_command: add, login_command: login, lines, then };
  });
  if (new Set(clients.map((client) => client.id)).size !== clients.length) invalid();
  return {
    schema: "oc.direct-mcp-setup/1", endpoint, transport: "streamable-http",
    authorization: "oauth-authorization-code-pkce", browser_confirmation: true, clients,
    ...(row.generic === undefined ? {} : { generic: text(row.generic, 400) }),
    instruction: row.instruction === undefined ? fallbackInstruction(origin) : text(row.instruction, 800),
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

/** Text that may be empty; still bounded and free of control characters. */
function optionalText(value: unknown, maximum: number): string {
  if (value === undefined || value === null || value === "") return "";
  return text(value, maximum);
}

function texts(value: unknown, maximum = 16): string[] {
  if (!Array.isArray(value) || value.length > maximum) invalid();
  return value.map((item) => text(item));
}

const AGENT_ID = /^[a-z][a-z0-9-]*$/;

function hosting(value: unknown): HostingSetup | undefined {
  if (value === undefined) return undefined;
  const row = object(value);
  if (row.schema !== "oc.hosting-setup/1" || row.agent !== "hosting" || row.wake !== "hosted") invalid();
  const optional = (item: unknown) => (item === null || item === undefined ? null : text(item, 600));
  const installCommand = optional(row.install_command);
  if (installCommand && !installCommand.includes("{token}")) invalid();
  if (!Array.isArray(row.agents) || row.agents.length > 32) invalid();
  return {
    schema: "oc.hosting-setup/1", label: text(row.label, 80), meaning: text(row.meaning, 600),
    install_url: optional(row.install_url), install_command: installCommand,
    registration_path: text(row.registration_path, 200),
    connect_command: text(row.connect_command, 600), project_command: text(row.project_command, 200),
    requirements: texts(row.requirements, 8).map((item) => text(item, 200)),
    agents: row.agents.map((item) => {
      const agent = object(item);
      const id = text(agent.id, 64);
      if (!AGENT_ID.test(id)) invalid();
      return { id, label: text(agent.label, 80) };
    }),
    agent: "hosting", wake: "hosted",
  };
}

function router(value: unknown): RouterSetup | undefined {
  if (value === undefined) return undefined;
  const row = object(value);
  if (row.schema !== "oc.router-setup/1" || typeof row.every_seconds !== "number"
      || !Number.isInteger(row.every_seconds) || row.every_seconds < 60 || row.every_seconds > 86_400
      || !Array.isArray(row.agents) || row.agents.length > 32) invalid();
  return {
    schema: "oc.router-setup/1", role: text(row.role, 64), first: text(row.first, 64),
    every_seconds: row.every_seconds, recurring: text(row.recurring, 600),
    agents: row.agents.map((item) => {
      const agent = object(item);
      const id = text(agent.id, 64);
      if (!AGENT_ID.test(id)) invalid();
      return { id, label: text(agent.label, 80), recipe: optionalText(agent.recipe, 600) };
    }),
  };
}

function directory(value: unknown, endpoint: string): DirectoryAgent[] | undefined {
  if (value === undefined) return undefined;
  if (!Array.isArray(value) || value.length > 64) invalid();
  const rows = value.map((item): DirectoryAgent => {
    const row = object(item);
    const id = text(row.id, 64);
    if (!AGENT_ID.test(id) || typeof row.verified !== "boolean" || !Array.isArray(row.roles)
        || row.roles.some((role) => role !== "hosting" && role !== "router")) invalid();
    const connect = row.connect == null ? null : object(row.connect);
    const lines = connect ? texts(connect.lines ?? [], 4).map((line) => text(line, 600)) : [];
    if (lines.length && !lines[0]!.includes(endpoint)) invalid();
    const hosted = row.hosting == null ? null : object(row.hosting);
    const resident = row.resident == null ? null : object(row.resident);
    return {
      id, name: text(row.name, 80), verified: row.verified, roles: row.roles as DirectoryAgent["roles"],
      connect: connect ? { lines, then: optionalText(connect.then, 400) } : null,
      hosting: hosted ? { install_hint: optionalText(hosted.install_hint, 400), login_hint: optionalText(hosted.login_hint, 200) } : null,
      resident: resident ? { schedule_recipe: text(resident.schedule_recipe, 600),
        ...(resident.wake == null ? {} : { wake: text(resident.wake, 64) }) } : null,
    };
  });
  if (new Set(rows.map((row) => row.id)).size !== rows.length) invalid();
  return rows;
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
  return {
    role: text(row.role, 128),
    tools: toolNames,
    ...(row.when === undefined ? {} : { when: text(row.when, 400) }),
    ...(typeof row.instruction === "string" ? { instruction: text(row.instruction, 1000) } : {}),
  };
}

/** Project only the bounded public contract; upstream cookies and unknown fields never escape. */
export function validateAgentSetup(value: unknown, origin: string): AgentSetupContract {
  const row = object(value);
  if (setupOrigin(origin) !== origin || !["oc.agent-setup/1", "oc.agent-setup/2", "oc.agent-setup/3", "oc.agent-setup/4"].includes(String(row.schema_version)) || row.product !== "ContextOctopus"
      || row.oc_origin !== origin || row.setup_url !== `${origin}/setup`
      || row.contract_url !== `${origin}/api/setup`) invalid();
  if (!Array.isArray(row.agents) || row.agents.length > 64) invalid();
  const agents = row.agents.map((item) => {
    const agent = object(item);
    const name = text(agent.name, 64);
    if (!/^[a-z][a-z0-9_-]*$/.test(name) || agent.mcp !== "supported") invalid();
    return { name, label: text(agent.label, 128), mcp: "supported" as const };
  });
  const dispatchContract = dispatch(row.dispatch);
  const hostingSetup = hosting(row.hosting);
  const routerSetup = router(row.router);
  const directoryRows = directory(row.directory, `${origin}/mcp`);
  const directMcpSetup = directMcp(row.direct_mcp, origin);
  const connect = connectSteps(row.connect);
  const consent = object(row.consent);
  const mcp = object(consent.mcp);
  if (mcp.required !== true) invalid();
  return {
    schema_version: "oc.agent-setup/1", product: "ContextOctopus", oc_origin: origin,
    setup_url: `${origin}/setup`, contract_url: `${origin}/api/setup`,
    ...(connect ? { connect } : {}),
    ...(directMcpSetup ? { direct_mcp: directMcpSetup } : {}),
    agents,
    ...(dispatchContract ? { dispatch: dispatchContract } : {}),
    ...(hostingSetup ? { hosting: hostingSetup } : {}),
    ...(routerSetup ? { router: routerSetup } : {}),
    ...(directoryRows ? { directory: directoryRows } : {}),
    consent: { mcp: { required: true, scope: text(mcp.scope) } },
    limitations: texts(row.limitations),
  };
}
