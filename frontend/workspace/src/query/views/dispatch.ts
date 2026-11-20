/**
 * Work dispatch views over `GET /v1/work/dispatch`, `GET /v1/work/lease` and
 * their commands. OC only records who holds which Task; it never starts an
 * Agent. Local checks fail fast on malformed arguments; OC App remains the
 * authorization authority and its refusals (for example 403 on a global
 * pause by a non-owner) pass through with their server text.
 */
import type {
  AgentPingReceipt, DispatchOverview, DispatchPauseReceipt, DispatchPauseRequest,
  Lease, LeaseControlAction, LeaseReceipt, TaskLeaseView,
} from "@oc/contract/work-dispatch";
import { setupOrigin, validateAgentSetup, type AutopilotSetup } from "@oc/contract/agent-setup";
import { rejected, type OcReader } from "./reader";

const PROJECT = /^[A-Za-z0-9._~-]{1,128}$/;
const TASK = /^[0-9]+$/;
const AGENT_KEY = /^\S{1,256}$/;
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

export function pingAgent(reader: OcReader, agentKey: string): Promise<AgentPingReceipt> {
  if (!AGENT_KEY.test(agentKey)) throw rejected(400, "invalid_agent_key");
  return reader.post("/v1/work/agents/ping", { agent_key: agentKey }) as Promise<AgentPingReceipt>;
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
  return `/cockpit?${new URLSearchParams({
    v: "work", work_view: "dag", ...(project ? { project } : {}), task: taskId,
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

/** One status chip per Agent: how soon it answers when OC has work for it. */
export function reachabilityLabel(state: DispatchOverview["agents"][number]["state"], heartbeatMinutes: number | null,
  wakeLevel?: DispatchOverview["agents"][number]["wake_level"]): string {
  if (state === "on_call") return wakeLevel === "resident" ? "随叫随到 · 自动驾驶" : "随叫随到";
  if (state === "periodic") return heartbeatMinutes ? `每 ${heartbeatMinutes} 分钟查看一次` : "定时查看";
  return "需要你提醒";
}

/** The copyable sentence a person gives an Agent so it reads the selected OC's own setup page. */
/** One Agent whose own MCP sign-in is known: the lines a person runs in its terminal. */
export interface AgentConnectCommand {
  readonly id: "claude" | "codex";
  readonly label: string;
  readonly lines: readonly string[];
  /** What the person does after the lines, in the Agent itself. */
  readonly then: string;
}

/** The exact commands for the Agents that sign in to an MCP server themselves. */
export function agentConnectCommands(mcpUrl: string): readonly AgentConnectCommand[] {
  return [
    { id: "claude", label: "Claude Code", lines: [`claude mcp add --transport http oc ${mcpUrl}`],
      then: "然后在 Claude Code 里输入 /mcp，选择 oc，在浏览器里同意一次。" },
    { id: "codex", label: "Codex", lines: [`codex mcp add oc --url ${mcpUrl}`, "codex mcp login oc"],
      then: "第二行会打开浏览器，在里面同意一次。" },
  ];
}

/**
 * The sentence for any other Agent that speaks MCP. It names the two things
 * connecting consists of, so the Agent does not have to discover them.
 */
export function agentConnectSentence(origin: string): string {
  return `请把你自己接入我的 OC：把 ${origin}/mcp 添加为名为 oc 的 MCP 服务（streamable-http），`
    + "然后发起它的 MCP 登录，我会在浏览器里同意一次。"
    + "连接成功后调用一次 work/claim/register-agent 登记你自己。"
    + `不要向我要密码或 token；做不到的步骤如实告诉我。完整说明在 ${origin}/setup 。`;
}

export function agentSetupInstruction(publicOrigin: string): {
  readonly setupUrl: string;
  readonly mcpUrl: string;
  readonly commands: readonly AgentConnectCommand[];
  readonly instruction: string;
} | null {
  const origin = setupOrigin(publicOrigin.replace(/\/+$/, "/"));
  if (!origin) return null;
  return {
    setupUrl: `${origin}/setup`,
    mcpUrl: `${origin}/mcp`,
    commands: agentConnectCommands(`${origin}/mcp`),
    instruction: agentConnectSentence(origin),
  };
}

export const wakeLevelLabel: Readonly<Record<DispatchOverview["agents"][number]["wake_level"], string>> = {
  resident: "OC 自动驾驶", events: "订阅 OC 事件", provider: "厂商消息接口", channel: "频道里提及",
  session: "会话内唤醒", heartbeat: "定时查看", human: "由你提醒",
};

/** Machines where OC Autopilot can run Tasks now, optionally for one Project. */
export function unattendedMachines(overview: DispatchOverview | undefined, project?: string | null): DispatchOverview["machines"] {
  return (overview?.machines ?? []).filter((machine) => machine.online
    && (!project || machine.projects.length === 0 || machine.projects.includes(project)));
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


/** The OC Autopilot section of this OC's public setup contract, or null when it has none. */
export async function autopilotSetup(reader: OcReader, publicOrigin: string, signal?: AbortSignal): Promise<AutopilotSetup | null> {
  const origin = setupOrigin(publicOrigin.replace(/\/+$/, "/"));
  if (!origin) return null;
  try {
    return validateAgentSetup(await reader.get("/api/setup", signal), origin).autopilot ?? null;
  } catch {
    return null;
  }
}


/** The install command with this registration's one-time code filled in. */
export function autopilotInstallCommand(setup: AutopilotSetup | null | undefined, token: string): string | null {
  if (!setup?.install_command || !/^oc_bootstrap_[A-Za-z0-9_-]{20,}$/.test(token)) return null;
  return setup.install_command.replace("{token}", token);
}

/** A signed-in person asks OC for a one-time OC Autopilot install code. */
export function createAutopilotRegistration(reader: OcReader): Promise<{ readonly token: string; readonly expires_in: number }> {
  return reader.post("/v1/account/autopilot/registrations", {}) as Promise<{ readonly token: string; readonly expires_in: number }>;
}

/** Forget a machine in Work; the answer names the credentials to revoke in Account. */
export function forgetAutopilotMachine(reader: OcReader, machine: string): Promise<{ readonly credential_labels: readonly string[] }> {
  return reader.post("/v1/work/machines/remove", { machine }) as Promise<{ readonly credential_labels: readonly string[] }>;
}
