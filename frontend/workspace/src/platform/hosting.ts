/**
 * Hosting Agents on this computer ("托管"), offered by the desktop client.
 *
 * The application owns a local process (the hosting component) that takes
 * Tasks from the connected OC and starts the Agents installed here over the
 * Agent Client Protocol. The person turns it on with one button; registration,
 * the credential and the process are the application's business and never
 * reach the page. A browser has no such thing.
 *
 * Everything below says only what the component reported: `status` and
 * `degradedReason` come from its state lines, `agents` from its check of this
 * computer. Nothing is inferred from timers.
 */

/** What the component found for one Agent of the directory on this computer. */
export type HostedAgentState =
  | "ready" | "installed" | "not-installed" | "needs-auth" | "version-too-low" | "launch-failed" | "unknown";

export interface HostedAgent {
  readonly id: string;
  /** The Agent's name from the directory. */
  readonly label: string;
  readonly state: HostedAgentState;
  /** False when the person excluded this Agent from hosting. */
  readonly allowed: boolean;
  /** When the component last checked it (ISO 8601, UTC), or null. */
  readonly checkedAt: string | null;
  /** A command the person can copy to install it; OC never runs it. */
  readonly installHint: string;
  /** The login command `openLogin` runs in the system terminal; shown as is. */
  readonly loginHint: string;
}

export interface HostedTask {
  readonly task: string;
  readonly title: string;
  readonly agent: string;
  readonly round: number;
  readonly restarts: number;
}

export type HostingPhase = "unavailable" | "off" | "starting" | "on" | "stopping" | "error";

/** What the running component last said about itself. */
export type HostingStatus = "starting" | "ready" | "degraded" | "stopping";

/** Why a running component cannot take work now; a closed set. */
export type HostingDegradedReason =
  | "no-agent-ready" | "no-project-folder" | "oc-unreachable" | "disk-low" | "daily-cap-reached";

/** Which Agent actions are confirmed with the person (in OC's messages). */
export type HostingConfirm = "ask" | "project-files" | "never";

export interface HostingState {
  readonly connectionEpoch?: number;
  /** False only when this client cannot host on this system or architecture; `reason` says why. */
  readonly available: boolean;
  readonly reason: string | null;
  readonly phase: HostingPhase;
  /** This computer is registered for hosting with the connected OC. */
  readonly enabled: boolean;
  readonly running: boolean;
  /** The component's last state line; null when it is not running or has not said anything yet. */
  readonly status: HostingStatus | null;
  /** Set only while `status` is "degraded". */
  readonly degradedReason: HostingDegradedReason | null;
  readonly machineLabel: string;
  /** OC Project → folder on this computer. Tasks are taken only for these. */
  readonly projects: Readonly<Record<string, string>>;
  /** Empty means every Agent the component reports ready. */
  readonly allowedAgents: readonly string[];
  readonly confirm: HostingConfirm;
  /** Start OC when the person signs in to this computer; hosting left on resumes with it. */
  readonly autostart: boolean;
  readonly concurrency: number;
  readonly holds: readonly HostedTask[];
  readonly tasksToday: number;
  readonly taskLimit: number | null;
  /** `null` until the component has checked this computer (it does so when hosting is turned on). */
  readonly agents: readonly HostedAgent[] | null;
  readonly engineReady: boolean | null;
  /** A closed code from the native host; the page words it with HOSTING_ERRORS. */
  readonly error: string | null;
}

export interface HostingSettings {
  readonly confirm?: HostingConfirm;
  /** 1–4 on the page; the component accepts up to 8. */
  readonly concurrency?: number;
  readonly allowedAgents?: readonly string[];
  readonly autostart?: boolean;
}

export interface HostingBridge {
  state(operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  /** Registers this computer the first time, starts hosting and checks the Agents here. */
  enable(operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  disable(operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  /** Stops hosting and withdraws this computer's hosting credential. */
  remove(operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  /** The native host shows the system folder picker; a cancelled picker changes nothing. */
  addProject(project: string, operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  removeProject(project: string, operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  configure(settings: HostingSettings, operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  /** 重新检查: ask the component again which Agents are ready here. */
  detectAgents(operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  /** 打开终端登录: opens the system terminal running this Agent's `loginHint`. */
  openLogin(agentId: string, operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  observe(listener: (state: HostingState) => void): () => void;
}

/** Plain words for a failure code of the native host. */
export const HOSTING_ERRORS: Readonly<Record<string, string>> = {
  not_bundled: "这个版本的 OC 在这台电脑的系统上还不能托管。",
  not_connected: "请先连接一个 OC，并允许这台电脑连接。",
  registration_refused: "OC 没有为这台电脑签发托管凭据，请重试。",
  registration_failed: "这台电脑没能向 OC 登记，请重试。",
  component_failed: "托管组件没有正常回应，请重试；多次出现请导出诊断日志。",
  start_failed: "托管没能启动。",
  keeps_stopping: "托管反复自行停止，已不再自动重启。请确认这台电脑上的 Agent 可用，然后重新开启。",
  invalid_project: "这个文件夹不能用于托管。请选一个具体的项目文件夹，不要选整个磁盘或主目录。",
  invalid_request: "托管设置无效。",
  busy: "托管正在处理上一个操作，请稍候。",
  agent_probe_failed: "托管引擎没能检查这台电脑上的 Agent。请重试；多次出现请导出诊断日志。",
  no_login_command: "这个 Agent 没有可以在终端里运行的登录命令。",
  terminal_failed: "没能打开终端，请自己打开一个终端运行登录命令。",
};

export const HOSTED_AGENT_STATE_LABEL: Readonly<Record<HostedAgentState, string>> = {
  ready: "就绪",
  installed: "已安装",
  "not-installed": "未安装",
  "needs-auth": "需要登录",
  "version-too-low": "版本过低",
  "launch-failed": "无法启动",
  unknown: "未检查",
};

/** The status line for each degraded reason (detailed design 5.5). */
export const HOSTING_DEGRADED: Readonly<Record<HostingDegradedReason, string>> = {
  "no-agent-ready": "托管开着，但没有可用的 Agent。",
  "no-project-folder": "托管开着，但还没有选项目文件夹，所以不会领任务。",
  "oc-unreachable": "连不上你的 OC，正在重试。手上的任务会继续做。",
  "disk-low": "这台电脑的磁盘不到 5 GB，暂停领新任务。",
  "daily-cap-reached": "今天已做满上限的任务，明天继续。",
};

export const HOSTING_CONFIRM_LABEL: Readonly<Record<HostingConfirm, string>> = {
  ask: "每次都问我",
  "project-files": "改项目里的文件不问，其余问我",
  never: "都不问",
};
