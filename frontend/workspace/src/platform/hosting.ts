/**
 * Hosting Agents on this computer ("本机托管"), offered by the desktop client.
 *
 * The application owns a local process that takes Tasks from the connected OC
 * and drives the Agents installed here. The person turns it on with one
 * button; registration, the credential and the process are the application's
 * business and never reach the page. A browser has no such thing.
 */

/** What the local engine says about one Agent kind on this computer. */
export type HostedAgentState = "ready" | "binary-missing" | "needs-auth" | "version-too-low" | "unavailable" | "unknown";

export interface HostedAgent {
  readonly id: string;
  readonly label: string;
  readonly state: HostedAgentState;
  /** False when the person excluded this Agent from hosting. */
  readonly allowed: boolean;
}

export interface HostedTask {
  readonly task: string;
  readonly title: string;
  readonly agent: string;
  readonly round: number;
  readonly restarts: number;
}

export type HostingPhase = "unavailable" | "off" | "starting" | "on" | "stopping" | "error";

export interface HostingState {
  readonly connectionEpoch?: number;
  /** False when this build cannot host on this system; `reason` says why. */
  readonly available: boolean;
  readonly reason: string | null;
  readonly phase: HostingPhase;
  /** This computer is registered for hosting with the connected OC. */
  readonly enabled: boolean;
  readonly running: boolean;
  readonly machineLabel: string;
  /** OC Project → folder on this computer. Tasks are taken only for these. */
  readonly projects: Readonly<Record<string, string>>;
  /** Empty means every Agent the engine reports ready. */
  readonly allowedAgents: readonly string[];
  readonly fullAccess: boolean;
  readonly concurrency: number;
  readonly holds: readonly HostedTask[];
  readonly tasksToday: number;
  readonly taskLimit: number | null;
  /** `null` until the person asked which Agents are ready here. */
  readonly agents: readonly HostedAgent[] | null;
  readonly engineReady: boolean | null;
  /** A closed code from the native host; the page words it. */
  readonly error: string | null;
}

export interface HostingBridge {
  state(operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  enable(operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  disable(operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  /** Stops hosting and withdraws this computer's hosting credential. */
  remove(operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  /** The native host shows the system folder picker; a cancelled picker changes nothing. */
  addProject(project: string, operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  removeProject(project: string, operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  configure(settings: { readonly fullAccess?: boolean; readonly concurrency?: number; readonly allowedAgents?: readonly string[] },
    operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  detectAgents(operationId?: string | null, connectionEpoch?: number | null): Promise<HostingState>;
  observe(listener: (state: HostingState) => void): () => void;
}

/** Plain words for a failure code of the native host. */
export const HOSTING_ERRORS: Readonly<Record<string, string>> = {
  not_bundled: "这个版本的 OC 在这台电脑的系统上还不能托管 Agent。",
  not_connected: "请先连接一个 OC，并允许这台电脑连接。",
  registration_refused: "OC 没有为这台电脑签发托管凭据，请重试。",
  registration_failed: "这台电脑没能向 OC 登记，请重试。",
  component_failed: "托管组件没有正常回应，请重试；多次出现请导出诊断日志。",
  start_failed: "托管没能启动。",
  keeps_stopping: "托管反复自行停止，已不再自动重启。请确认这台电脑上的 Agent 可用，然后重新开启。",
  invalid_project: "这个文件夹不能用于托管。请选一个具体的项目文件夹，不要选整个磁盘或主目录。",
  invalid_request: "托管设置无效。",
  busy: "托管正在处理上一个操作，请稍候。",
};

export const HOSTED_AGENT_STATE_LABEL: Readonly<Record<HostedAgentState, string>> = {
  ready: "就绪", "binary-missing": "未安装", "needs-auth": "需要登录", "version-too-low": "版本过低",
  unavailable: "不可用", unknown: "未知",
};
