/**
 * Work dispatch views over `GET /v1/work/dispatch`, `GET /v1/work/lease` and
 * their commands. OC only records who holds which Task; it never starts an
 * Agent. Local checks fail fast on malformed arguments; OC App remains the
 * authorization authority and its refusals (for example 403 on a global
 * pause by a non-owner) pass through with their server text.
 */
import type {
  AgentExecutor, DispatchOverview, DispatchPauseReceipt, DispatchPauseRequest,
  Lease, LeaseControlAction, LeaseReceipt, TaskLeaseView,
} from "@oc/contract/work-dispatch";
import { setupOrigin, validateAgentSetup, type DirectoryAgent, type HostingSetup, type RouterSetup } from "@oc/contract/agent-setup";
import { rejected, type OcReader } from "./reader";

const PROJECT = /^[A-Za-z0-9._~-]{1,128}$/;
const TASK = /^[0-9]+$/;
const CONTROL_ACTIONS = new Set<LeaseControlAction>(["stop", "pause", "resume", "steer"]);

function requireProject(project: string): string {
  if (!PROJECT.test(project)) throw rejected(404, "not_found");
  return project;
}

function requireTask(taskId: string): string {
  if (!TASK.test(taskId)) throw rejected(404, "not_found");
  return taskId;
}

async function found<T>(value: Promise<unknown>): Promise<T> {
  const result = await value;
  if (result == null) throw rejected(404, "not_found");
  return result as T;
}

/** `project`: "" for everything the caller can see, "none" for Tasks without a Project, or a slug. */
export function dispatchOverview(reader: OcReader, project = "", signal?: AbortSignal): Promise<DispatchOverview> {
  const query = project ? `?project=${encodeURIComponent(requireProject(project))}` : "";
  return found<DispatchOverview>(reader.get(`/v1/work/dispatch${query}`, signal));
}

export function setDispatchPause(reader: OcReader, request: DispatchPauseRequest): Promise<DispatchPauseReceipt> {
  if (typeof request.paused !== "boolean") throw rejected(400, "invalid_dispatch_pause", "paused must be a boolean");
  return reader.post("/v1/work/dispatch/pause", {
    paused: request.paused,
    // A real Project slug or nothing (global); "none" is not a pause scope.
    ...(request.project ? { project: request.project === "none" ? requireProject("") : requireProject(request.project) } : {}),
    ...(request.note?.trim() ? { note: request.note.trim() } : {}),
  }) as Promise<DispatchPauseReceipt>;
}


export function taskLease(reader: OcReader, taskId: string, signal?: AbortSignal): Promise<TaskLeaseView> {
  const params = new URLSearchParams({ task_id: requireTask(taskId), limit: "100" });
  return found<TaskLeaseView>(reader.get(`/v1/work/lease?${params.toString()}`, signal));
}

export function controlLease(reader: OcReader, taskId: string, action: LeaseControlAction, options: {
  readonly note?: string; readonly expectedControlRevision?: number;
} = {}): Promise<LeaseReceipt> {
  if (!CONTROL_ACTIONS.has(action)) throw rejected(400, "invalid_lease_control");
  const note = options.note?.trim() ?? "";
  if (action === "steer" && !note) throw rejected(400, "invalid_lease_control", "steer requires a note");
  return reader.post("/v1/work/lease/control", {
    task_id: requireTask(taskId), action,
    ...(note ? { note } : {}),
    ...(typeof options.expectedControlRevision === "number" ? { expected_control_revision: options.expectedControlRevision } : {}),
  }) as Promise<LeaseReceipt>;
}

export function controlHostedSession(reader: OcReader, sessionRef: string, action: LeaseControlAction, options: {
  readonly note?: string; readonly expectedControlRevision?: number;
} = {}): Promise<LeaseReceipt> {
  if (!/^hs_[a-f0-9]{24}$/.test(sessionRef)) throw rejected(404, "not_found");
  if (!CONTROL_ACTIONS.has(action)) throw rejected(400, "invalid_lease_control");
  const note = options.note?.trim() ?? "";
  if (action === "steer" && !note) throw rejected(400, "invalid_lease_control", "steer requires a note");
  return reader.post("/v1/work/session/control", {
    session_ref: sessionRef, action,
    ...(note ? { note } : {}),
    ...(typeof options.expectedControlRevision === "number" ? { expected_control_revision: options.expectedControlRevision } : {}),
  }) as Promise<LeaseReceipt>;
}

export function answerLease(reader: OcReader, taskId: string, answer: string, questionId?: string): Promise<LeaseReceipt> {
  const text = answer.trim();
  if (!text) throw rejected(400, "invalid_lease_answer", "answer is required");
  return reader.post("/v1/work/lease/answer", {
    task_id: requireTask(taskId), answer: text,
    ...(questionId ? { question_id: questionId } : {}),
  }) as Promise<LeaseReceipt>;
}

// ---- Presentation helpers (pure, shared by desktop and mobile) -------------

/** `work://task/<id>` (the persisted Task identity, ADR 0156) → its id. */
export function taskFromRef(ref: string | null | undefined): { readonly taskId: string } | null {
  const match = /^work:\/\/task\/([0-9]{1,20})$/.exec(ref ?? "");
  return match ? { taskId: match[1]! } : null;
}

/**
 * The Task detail: the Work dependency graph with this Task opened. A Project
 * filter is kept only when the caller is already filtering by one.
 */
export function taskDetailHref(taskId: string, project?: string | null): string {
  // The Task opens as the selected object beside its dependency graph.
  return `/cockpit?${new URLSearchParams({
    v: "work", work_view: "dag", ...(project ? { project } : {}), task: taskId, sel: taskId,
  }).toString()}`;
}

/** "algorithm_practice" or "无项目" — how a Task's optional Project reads. */
export function taskProjectLabel(project: string | null | undefined): string {
  return project || "无项目";
}

export const leaseStateLabel: Readonly<Record<Lease["state"], string>> = {
  active: "进行中", waiting_human: "等你回答", succeeded: "已完成",
  released: "已交还", expired: "已过期", revoked: "已停止",
};

/** One status chip per Agent: does it take work by itself, or when its person says so. */
export function reachabilityLabel(state: DispatchOverview["agents"][number]["state"]): string {
  return state === "on_call" ? "自动领取 · 托管中" : "由你提醒";
}

/** One Agent whose own MCP sign-in is known: the lines a person runs in its terminal. */
export interface AgentConnectCommand {
  readonly id: string;
  readonly label: string;
  readonly lines: readonly string[];
  /** What the person does after the lines, in the Agent itself. */
  readonly then: string;
}

export interface AgentSetupInstruction {
  readonly setupUrl: string;
  readonly mcpUrl: string;
  readonly commands: readonly AgentConnectCommand[];
  readonly instruction: string;
  /** The Agent directory (agent-setup/4); empty from older servers. */
  readonly directory: readonly DirectoryAgent[];
  readonly router: RouterSetup | null;
}

/**
 * How to connect an Agent, as this OC says it (06-F7 / 08-A2): commands and the
 * sentence come from the server's setup contract; the page only renders them.
 * Signed-in pages read `/v1/distribution/setup` (the desktop transport reaches
 * only `/v1`); it is the same contract as the public `/api/setup`.
 */
export async function agentSetupInstruction(reader: OcReader, signal?: AbortSignal): Promise<AgentSetupInstruction | null> {
  const value = await reader.get("/v1/distribution/setup", signal) as { oc_origin?: unknown } | null;
  const origin = typeof value?.oc_origin === "string" ? setupOrigin(value.oc_origin) : null;
  if (!value || !origin) return null;
  const contract = validateAgentSetup(value, origin);
  const direct = contract.direct_mcp;
  if (!direct) return null;
  return {
    setupUrl: contract.setup_url,
    mcpUrl: direct.endpoint,
    commands: direct.clients.map((client) => ({ id: client.id, label: client.label, lines: client.lines, then: client.then })),
    instruction: direct.instruction,
    directory: contract.directory ?? [],
    router: contract.router ?? null,
  };
}


/**
 * What the Agent page can offer to copy (resource-experience spec 8.1). The
 * address comes from this OC's setup contract only; a reason replaces it when
 * there is nothing safe to copy, so a page never shows an empty or guessed line.
 *
 * - `unreadable`: the request failed or the contract was malformed.
 * - `insecure`: this OC names an address that is neither HTTPS nor loopback.
 * - `mismatch`: the contract and `/v1/server-info` name two different addresses.
 */
export type AgentSetupState =
  | { readonly state: "ready"; readonly origin: string; readonly setup: AgentSetupInstruction }
  | { readonly state: "unreadable"; readonly detail: string }
  | { readonly state: "insecure"; readonly origin: string }
  | { readonly state: "mismatch"; readonly origin: string; readonly reported: string };

/** `invalid_setup_origin <address>` from a 422: the address the server refused to publish. */
function refusedOrigin(error: unknown): string | null {
  const message = error instanceof Error ? error.message : "";
  const match = /^invalid_setup_origin\s+(\S+)/.exec(message);
  return match && match[1] !== "-" ? match[1]! : match ? "" : null;
}

/**
 * Read the setup contract and decide what may be copied. `reported` is
 * `/v1/server-info`'s `public_origin`; it is compared only when present (older
 * servers and an unconfigured local OC leave it empty).
 */
export async function agentSetupState(reader: OcReader, reported: string | null, signal?: AbortSignal): Promise<AgentSetupState> {
  let value: { oc_origin?: unknown } | null;
  try {
    value = await reader.get("/v1/distribution/setup", signal) as { oc_origin?: unknown } | null;
  } catch (error) {
    if ((error as { name?: unknown } | null)?.name === "AbortError") throw error;
    const refused = refusedOrigin(error);
    if (refused) return { state: "insecure", origin: refused };
    if (refused === "") return { state: "unreadable", detail: "这台 OC 没有报告自己的对外地址。" };
    return { state: "unreadable", detail: error instanceof Error && error.message ? error.message : "请求没有完成。" };
  }
  if (!value) return { state: "unreadable", detail: "这台 OC 没有提供接入信息。" };
  const raw = typeof value.oc_origin === "string" ? value.oc_origin : "";
  const origin = raw ? setupOrigin(raw) : null;
  if (!origin) return raw ? { state: "insecure", origin: raw } : { state: "unreadable", detail: "这台 OC 没有报告自己的对外地址。" };
  const known = reported ? setupOrigin(reported) ?? reported.replace(/\/+$/, "") : "";
  if (known && known !== origin) return { state: "mismatch", origin, reported: known };
  let contract: ReturnType<typeof validateAgentSetup>;
  try { contract = validateAgentSetup(value, origin); } catch { return { state: "unreadable", detail: "接入信息的格式不对，可能是 OC 版本太旧或太新。" }; }
  const direct = contract.direct_mcp;
  if (!direct) return { state: "unreadable", detail: "这台 OC 的接入信息里没有 MCP 地址。" };
  return {
    state: "ready", origin,
    setup: {
      setupUrl: contract.setup_url, mcpUrl: direct.endpoint,
      commands: direct.clients.map((client) => ({ id: client.id, label: client.label, lines: client.lines, then: client.then })),
      instruction: direct.instruction, directory: contract.directory ?? [], router: contract.router ?? null,
    },
  };
}

/**
 * The one way the Agent page recommends (spec 8.2): the way used last on this
 * device, else the first command the server lists, else the general sentence.
 * `others` keeps the server's order and always ends with the sentence.
 */
export function recommendedConnect(setup: AgentSetupInstruction, lastUsed: string | null): {
  readonly primary: AgentConnectCommand | "sentence";
  readonly others: readonly (AgentConnectCommand | "sentence")[];
} {
  const runnable = setup.commands.filter((command) => command.lines.length > 0);
  const remembered = lastUsed === "sentence" ? "sentence" : runnable.find((command) => command.id === lastUsed);
  const primary = remembered ?? runnable[0] ?? "sentence";
  const all: (AgentConnectCommand | "sentence")[] = [...setup.commands, "sentence"];
  return { primary, others: all.filter((item) => item !== primary) };
}

/** Hosting computers that can run Tasks now, optionally for one Project. */
export function unattendedMachines(overview: DispatchOverview | undefined, project?: string | null): DispatchOverview["machines"] {
  return (overview?.machines ?? []).filter((machine) => machine.online
    && (!project || machine.projects.length === 0 || machine.projects.includes(project)));
}

/** Automatic Agent executors that can serve one Project; offline rows stay visible to explain prior choices. */
export function agentExecutors(overview: DispatchOverview | undefined, project?: string | null): readonly AgentExecutor[] {
  const declared = overview?.executors;
  const rows: readonly AgentExecutor[] = declared === undefined ? (overview?.machines ?? []).flatMap((machine) => machine.agents.map((agent) => ({
    executor_ref: `agent-executor://${encodeURIComponent(machine.machine)}/${encodeURIComponent(agent)}`,
    kind: "hosted" as const, label: `${machine.label} · ${agent}`,
    machine: machine.machine, machine_label: machine.label, agent, agent_label: agent,
    projects: machine.projects, available: machine.online, capacity: machine.capacity,
    // One hosting driver's slots are shared by all Agent kinds on its machine.
    active: machine.held.length,
  }))) : declared;
  return rows.filter((executor) => !project
    || executor.projects.length === 0 || executor.projects.includes(project));
}

export function executorLoadLabel(executor: AgentExecutor): string {
  if (!executor.available) return "当前离线";
  if (executor.active >= executor.capacity) return `${executor.active}/${executor.capacity} 正在执行 · 新任务会排队`;
  return `${executor.active}/${executor.capacity} 正在执行`;
}

/** "build-01 · 1/2 在做" — what a machine is doing right now. */
export function machineLoadLabel(machine: DispatchOverview["machines"][number]): string {
  if (!machine.online) return "离线";
  return `${machine.held.length}/${machine.capacity} 在做`;
}

/** A short Chinese duration such as "3 分钟" or "2 小时". */
export function durationLabel(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds) || seconds < 0) return "—";
  if (seconds < 60) return `${Math.round(seconds)} 秒`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} 分钟`;
  const hours = Math.round(minutes / 6) / 10;
  return hours < 48 ? `${hours} 小时` : `${Math.round(hours / 24)} 天`;
}

export function instantLabel(value: string | null | undefined): string {
  if (!value) return "—";
  const instant = Date.parse(value);
  return Number.isNaN(instant) ? value : new Date(instant).toLocaleString("zh-CN", { hour12: false });
}


/** The hosting section of this OC's public setup contract, or null when it has none. */
export async function hostingSetup(reader: OcReader, publicOrigin: string, signal?: AbortSignal): Promise<HostingSetup | null> {
  const origin = setupOrigin(publicOrigin.replace(/\/+$/, "/"));
  if (!origin) return null;
  try {
    return validateAgentSetup(await reader.get("/api/setup", signal), origin).hosting ?? null;
  } catch {
    return null;
  }
}


/** The install command with this registration's one-time code filled in. */
export function hostingInstallCommand(setup: HostingSetup | null | undefined, token: string): string | null {
  if (!setup?.install_command || !/^oc_bootstrap_[A-Za-z0-9_-]{20,}$/.test(token)) return null;
  return setup.install_command.replace("{token}", token);
}

/** A signed-in person asks OC for a one-time hosting install code. */
export function createHostingRegistration(reader: OcReader): Promise<{ readonly token: string; readonly expires_in: number }> {
  return reader.post("/v1/account/hosting/registrations", {}) as Promise<{ readonly token: string; readonly expires_in: number }>;
}

/** Forget a machine in Work; the answer names the credentials to revoke in Account. */
export function forgetHostingMachine(reader: OcReader, machine: string): Promise<{ readonly credential_labels: readonly string[] }> {
  return reader.post("/v1/work/machines/remove", { machine }) as Promise<{ readonly credential_labels: readonly string[] }>;
}
