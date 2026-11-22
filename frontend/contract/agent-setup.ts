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

/** One Agent whose own MCP sign-in is known: the lines a person runs, then what they do. */
export interface DirectMcpClient {
  id: "claude" | "codex";
  label: string;
  connection_name: "oc";
  add_command: string;
  login_command: string;
  completion: string;
  /** What a person runs in a terminal (servers before agent-setup/3: derived from the commands). */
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
  after_connect?: { tool: typeof REGISTER_AGENT_TOOL; instruction: string };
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
 * and `authorization` (sent by servers before agent-setup/3) are dropped.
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
  autopilot?: AutopilotSetup;
  agents: Array<{ name: string; label: string; mcp: "supported" }>;
  consent: { mcp: { required: true; scope: string } };
  limitations: string[];
}

/** The sentence older servers did not send; built from the same two facts. */
function fallbackInstruction(origin: string): string {
  return `请把你自己接入我的 OC：把 ${origin}/mcp 添加为名为 oc 的 MCP 服务（streamable-http），`
    + "然后发起它的 MCP 登录，我会在浏览器里同意一次。"
    + `连接成功后调用一次 ${REGISTER_AGENT_TOOL} 登记你自己。`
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
      || row.clients.length < 1 || row.clients.length > 4) invalid();
  // Only the exact commands for this endpoint are accepted: a page never shows
  // a command a server made up.
  const known: Record<DirectMcpClient["id"], { label: string; add: string; login: string; lines: string[]; then: string }> = {
    claude: { label: "Claude Code", add: `claude mcp add --transport http oc ${endpoint}`, login: "/mcp",
      lines: [`claude mcp add --transport http oc ${endpoint}`], then: "然后在 Claude Code 里输入 /mcp，选择 oc，在浏览器里同意一次。" },
    codex: { label: "Codex", add: `codex mcp add oc --url ${endpoint}`, login: "codex mcp login oc",
      lines: [`codex mcp add oc --url ${endpoint}`, "codex mcp login oc"], then: "第二行会打开浏览器，在里面同意一次。" },
  };
  const clients = (row.clients as unknown[]).map((item) => {
    const client = object(item);
    const expected = known[client.id as DirectMcpClient["id"]];
    if (!expected || client.label !== expected.label || client.connection_name !== "oc"
        || client.add_command !== expected.add || client.login_command !== expected.login) invalid();
    // Lines are accepted only when they are exactly this endpoint's commands.
    if (client.lines !== undefined && (!Array.isArray(client.lines)
        || client.lines.some((line) => line !== expected.add && line !== expected.login))) invalid();
    return { id: client.id as DirectMcpClient["id"], label: expected.label, connection_name: "oc" as const,
      add_command: expected.add, login_command: expected.login, completion: text(client.completion, 300),
      lines: client.lines === undefined ? expected.lines : (client.lines as string[]),
      then: client.then === undefined ? expected.then : text(client.then, 300) };
  });
  if (new Set(clients.map((client) => client.id)).size !== clients.length) invalid();
  const after = row.after_connect === undefined ? undefined : object(row.after_connect);
  if (after && after.tool !== REGISTER_AGENT_TOOL) invalid();
  return {
    schema: "oc.direct-mcp-setup/1", endpoint, transport: "streamable-http",
    authorization: "oauth-authorization-code-pkce", browser_confirmation: true, clients,
    ...(row.generic === undefined ? {} : { generic: text(row.generic, 400) }),
    ...(after ? { after_connect: { tool: REGISTER_AGENT_TOOL, instruction: text(after.instruction, 600) } } : {}),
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

function texts(value: unknown, maximum = 16): string[] {
  if (!Array.isArray(value) || value.length > maximum) invalid();
  return value.map((item) => text(item));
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
  if (setupOrigin(origin) !== origin || !["oc.agent-setup/1", "oc.agent-setup/2", "oc.agent-setup/3"].includes(String(row.schema_version)) || row.product !== "ContextOctopus"
      || row.oc_origin !== origin || row.setup_url !== `${origin}/setup`
      || row.contract_url !== `${origin}/api/setup`) invalid();
  if (!Array.isArray(row.agents) || row.agents.length > 16) invalid();
  const agents = row.agents.map((item) => {
    const agent = object(item);
    const name = text(agent.name, 64);
    if (!/^[a-z][a-z0-9_-]*$/.test(name) || agent.mcp !== "supported") invalid();
    return { name, label: text(agent.label, 128), mcp: "supported" as const };
  });
  const dispatchContract = dispatch(row.dispatch);
  const autopilotSetup = autopilot(row.autopilot);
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
    ...(autopilotSetup ? { autopilot: autopilotSetup } : {}),
    consent: { mcp: { required: true, scope: text(mcp.scope) } },
    limitations: texts(row.limitations),
  };
}
