import type { TaskProjection } from "../../contract/task";

/**
 * 工作项的**生命周期轴**。
 *
 * ## 为什么要单独一根轴
 * 运行页原来的一级分组是 `holder`(等我 / Agent / 外部 / 已收束),但那五个值不在同一根轴上:
 * 前三个回答"球在谁手里",`已收束` 回答"走到哪一步了"。两根正交的轴被投影成一根,
 * 结果就是「运行中 / 待启动 / 阻塞」这类**生命周期**没有位置 —— 那一格被持球者占了。
 *
 * 拆开之后:生命周期当**主镜头**,持球者当**次级筛选**,两排 chip。
 * 这与收件箱(MessageDeck)、团队门户(oc-lens)、项目页(oc-lensbar)是同一个范式 ——
 * 一个仓里同一件事只应该有一种做法。
 *
 * 二维矩阵在列表页不主流也不好扫:Linear / GitHub / Sentry 都是
 * **一根主轴当 tab + 其余当筛选 chip**。换成两排 chip 后筛选组合一个没少:
 * 原来那个「阻塞 × 等我」格子 = 现在两个 chip,URL 仍是 `st=blocked&hold=human`。
 */
export type WorkItemLifecycle = "blocked" | "working" | "queued" | "done" | "ended";

/** 未终态三档 —— 有持球者的那三档。 */
export type ActiveLifecycle = "blocked" | "working" | "queued";

/** 终态两档 —— 没有持球者,不假装有。 */
export type TerminalLifecycle = "done" | "ended";

export type WorkItemHolder = "human" | "agent" | "external";

/** 未终态的三档,列表与矩阵共用这一个顺序。 */
export const ACTIVE_LIFECYCLES: ActiveLifecycle[] = ["blocked", "working", "queued"];

/** 终态两档。默认不进列表,只经矩阵进入 —— 存量视图不该被已经了结的事撑满。 */
export const TERMINAL_LIFECYCLES: TerminalLifecycle[] = ["done", "ended"];

export const HOLDERS: WorkItemHolder[] = ["human", "agent", "external"];

export const LIFECYCLE_LABEL: Record<WorkItemLifecycle, string> = {
  blocked: "阻塞",
  working: "进行中",
  queued: "待启动",
  done: "已完成",
  ended: "已终止",
};

export const HOLDER_LABEL: Record<WorkItemHolder, string> = {
  human: "等我",
  agent: "Agent",
  external: "外部",
};

/**
 * 矩阵坐标。`null` = **未归因**:源没给出可判的 state 或 holder。
 * 它不是第六种生命周期,也不是第四个持球者 —— 把它塞进任何一格都是拿已知冒充未知。
 */
export type WorkItemCell =
  | { lifecycle: ActiveLifecycle; holder: WorkItemHolder }
  | { lifecycle: TerminalLifecycle }
  | null;

/**
 * 行上值得一提的 substate。
 *
 * `waiting-agent` / `waiting-backend` / `waiting-external` 与持球者 chip 说的是同一件事,
 * 印在行上纯属冗余;`unknown` 是"源没细化",也不是一种状态。
 * 只有下面这三个回答了"**为什么**卡在这里",才值得占一个 chip。
 */
const NOTEWORTHY_SUBSTATES = new Set(["waiting-dependency", "dependency-failed", "stalled"]);

export function isNoteworthySubstate(substate?: string): boolean {
  return substate != null && NOTEWORTHY_SUBSTATES.has(substate);
}

/**
 * A2A 的 9 个 state 压成人可判的 5 档。
 *
 * `WORKING` 要靠 substate 再分:`queued` 是还没真正开工,
 * `waiting-dependency` / `dependency-failed` / `stalled` 是卡住了,其余是真的在推进。
 * substate 缺失时仍算"进行中" —— `WORKING` 本身就是进行中,substate 只细化"在等什么",
 * 缺它不代表状态未知。真正未知的只有 `UNSPECIFIED`。
 */
function lifecycleOf(task: TaskProjection): WorkItemLifecycle | null {
  switch (task.state) {
    case "TASK_STATE_SUBMITTED":
      return "queued";
    case "TASK_STATE_INPUT_REQUIRED":
    case "TASK_STATE_AUTH_REQUIRED":
      return "blocked";
    case "TASK_STATE_COMPLETED":
      return "done";
    case "TASK_STATE_FAILED":
    case "TASK_STATE_CANCELED":
    case "TASK_STATE_REJECTED":
      return "ended";
    case "TASK_STATE_WORKING":
      if (task.substate === "queued") return "queued";
      if (task.substate === "waiting-dependency"
        || task.substate === "dependency-failed"
        || task.substate === "stalled") return "blocked";
      return "working";
    default:
      return null;
  }
}

export function workItemCell(task: TaskProjection): WorkItemCell {
  const lifecycle = lifecycleOf(task);
  if (lifecycle == null) return null;
  if (lifecycle === "done" || lifecycle === "ended") return { lifecycle };
  const holder = task.holder;
  if (holder !== "human" && holder !== "agent" && holder !== "external") return null;
  return { lifecycle, holder };
}

/** URL 里的 `st` 值域。`unknown` 专指未归因那一桶,不与任何 A2A state 对应。 */
export type LifecycleFilter = WorkItemLifecycle | "unknown";

export function isLifecycleFilter(value: string): value is LifecycleFilter {
  return value === "unknown"
    || (ACTIVE_LIFECYCLES as string[]).includes(value)
    || (TERMINAL_LIFECYCLES as string[]).includes(value);
}

export function isHolderFilter(value: string): value is WorkItemHolder {
  return (HOLDERS as string[]).includes(value);
}

/**
 * 主镜头的取值。`open`(未收束)是**默认档**,不是"全部" —— 存量视图不该被已经了结的事撑满,
 * 而把它写成一个显式的 chip 比藏一条"终态默认不进列表"的暗规矩诚实。
 */
export type LifecycleLens = LifecycleFilter | "open";

/** 这条工作项落在主镜头的哪一档上。 */
export function lifecycleLensOf(task: TaskProjection): LifecycleFilter {
  const cell = workItemCell(task);
  return cell === null ? "unknown" : cell.lifecycle;
}

export function holderOf(task: TaskProjection): WorkItemHolder | null {
  const cell = workItemCell(task);
  return cell !== null && "holder" in cell ? cell.holder : null;
}

export function matchesLifecycleLens(task: TaskProjection, lens: LifecycleLens): boolean {
  const key = lifecycleLensOf(task);
  // 未收束 = 除两个终态之外的一切(含未归因)。未归因也还没了结,它属于这里。
  if (lens === "open") return key !== "done" && key !== "ended";
  return key === lens;
}
