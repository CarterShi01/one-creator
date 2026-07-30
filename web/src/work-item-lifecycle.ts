import type { TaskProjection } from "../../contract/task";

/**
 * 工作项的**生命周期轴**。
 *
 * ## 为什么要单独一根轴
 * 运行页原来的一级分组是 `holder`(等我 / Agent / 外部 / 已收束),但那五个值不在同一根轴上:
 * 前三个回答"球在谁手里",`已收束` 回答"走到哪一步了"。两根正交的轴被投影成一根,
 * 结果就是「运行中 / 待启动 / 阻塞」这类**生命周期**没有位置 —— 那一格被持球者占了。
 *
 * 拆开之后:生命周期当行、持球者当列,交叉出一个稀疏矩阵。
 *
 * ## 为什么行序是 阻塞 → 进行中 → 待启动
 * 不是按时间顺序,是按**例外优先**。配上列序(等我 → Agent → 外部),
 * `阻塞 × 等我` 落在左上第一格 —— 那个数就是"我欠系统几件事",全页最该先看的一个数。
 */
export type WorkItemLifecycle = "blocked" | "working" | "queued" | "done" | "ended";

/** 未终态三档 —— 矩阵里有持球者列的那三行。 */
export type ActiveLifecycle = "blocked" | "working" | "queued";

/** 终态两档 —— 没有持球者,不假装有格子。 */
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

/** `st` 与 `hold` 取交集。终态与未归因没有持球者,此时 `hold` 不参与判断。 */
export function matchesWorkItemFilter(
  task: TaskProjection,
  st: LifecycleFilter | null,
  hold: WorkItemHolder | null,
): boolean {
  const cell = workItemCell(task);
  if (st === "unknown") return cell === null;
  if (cell === null) return st == null && hold == null;
  if (st != null && cell.lifecycle !== st) return false;
  if (hold != null) return "holder" in cell && cell.holder === hold;
  return true;
}

export interface WorkItemMatrix {
  /** `active[lifecycle][holder]` —— 未终态的三行 × 三列。 */
  active: Record<ActiveLifecycle, Record<WorkItemHolder, number>>;
  activeRowTotal: Record<ActiveLifecycle, number>;
  terminal: Record<TerminalLifecycle, number>;
  unattributed: number;
}

export function buildWorkItemMatrix(tasks: TaskProjection[]): WorkItemMatrix {
  const zeroRow = (): Record<WorkItemHolder, number> => ({ human: 0, agent: 0, external: 0 });
  const matrix: WorkItemMatrix = {
    active: { blocked: zeroRow(), working: zeroRow(), queued: zeroRow() },
    activeRowTotal: { blocked: 0, working: 0, queued: 0 },
    terminal: { done: 0, ended: 0 },
    unattributed: 0,
  };
  for (const task of tasks) {
    const cell = workItemCell(task);
    if (cell === null) {
      matrix.unattributed += 1;
    } else if ("holder" in cell) {
      matrix.active[cell.lifecycle][cell.holder] += 1;
      matrix.activeRowTotal[cell.lifecycle] += 1;
    } else {
      matrix.terminal[cell.lifecycle] += 1;
    }
  }
  return matrix;
}
