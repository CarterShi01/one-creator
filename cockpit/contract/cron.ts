import type { CronJobProjection } from "./board.js";

/**
 * 定时任务的**按需**契约 —— 快照之外的那一半。
 *
 * 快照(`CronJobProjection`,住 `contract/board.ts`)是常驻的 metadata-only 列表:
 * 名称、节奏、状态、下次/上次。本文件是点开某个 job 之后才拉的东西:
 * **正文**、运行历史、单次输出,以及写动作的闭集。
 *
 * ★ 为什么正文不能进快照(ADR 0062 + 0082 §4):快照是常驻的、每个消费者都拿得到的,
 * 而 cron 的 `prompt` 是**定时、无人在环地**喂给 agent 的指令。把它塞进快照 =
 * 让一份自由文本的 agent 指令长驻在公网面板的内存里。所以正文只在按需路径上出、
 * 瞬时用 —— 与 ADR 0083 的 `kanban_card`(卡正文的唯一出口)同一条纪律。
 *
 * ⚠️ 契约字段不许在本仓单方面改。要改先回私域(one-creator)对齐 —— 那边
 * `brain-mcp/domains/schedule/cron_tools.py::shape_detail` 是构造式白名单,不 pick 就不存在。
 */

export type { CronJobProjection };

/** token / 成本元数据。**字段全部可选** —— 解析不出就不出这个键,绝不填 0 冒充已知。 */
export interface CronRunUsage {
  model?: string;
  provider?: string;
  estimated_cost_usd?: number;
  duration_seconds?: number;
  input_tokens?: number;
  output_tokens?: number;
  total_tokens?: number;
}

/** 一次运行的清单项(不含正文 —— 列表一次要渲染几十条)。 */
export interface CronRunSummary {
  filename: string;
  size: number;
  /** epoch 秒(浮点)。前端自行 `new Date(modified * 1000)`。 */
  modified: number;
  usage: CronRunUsage;
}

export interface CronRunPage {
  job_id: string;
  runs: CronRunSummary[];
  total: number;
  offset: number;
}

/** 单次运行的完整输出。 */
export interface CronRunDetail {
  job_id: string;
  filename: string;
  content: string;
  snippet: string;
  usage: CronRunUsage;
}

/**
 * 一个 job 的按需详情。比 `CronJobProjection` 多的就是 `prompt` / `script` 两个正文字段。
 *
 * ★ **没有 `workdir`**,是刻意的:那是私域宿主的绝对路径,属拓扑不属状态,
 * 泄漏的是目录布局/用户名/部署结构,对创始人毫无用处、对攻击者是现成侦察材料。
 */
export interface CronJobDetail {
  id: string;
  name: string;
  schedule: string;
  schedule_display: string | null;
  enabled: boolean;
  state: string | null;
  next_run_at: string | null;
  last_run_at: string | null;
  last_status: string | null;
  last_error: string | null;
  profile: string | null;
  model: string | null;
  provider: string | null;
  deliver: string | null;
  skills: string[];
  no_agent: boolean;
  prompt: string | null;
  script: string | null;
}

/**
 * 本进程的在跑状态。
 *
 * ★ 字段叫 `running_here` 而不是 `running`,是刻意的:这张表只认 **brain-mcp 本进程**
 * 起的运行 —— Hermes scheduler 或 WebUI 触发的,它看不见。所以 UI **永不能**
 * 把 `running_here: false` 呈现成"这个 job 没在跑"。
 */
export interface CronRunningStatus {
  job_id: string;
  running_here: boolean;
  elapsed: number;
}

/** 可改字段闭集。与私域 `cron_tools.UPDATABLE` 对齐 —— 两边都改才算改。 */
export interface CronUpdatableFields {
  name?: string;
  prompt?: string;
  schedule?: string;
  deliver?: string;
  skills?: string[];
  /** 空串 = 清除覆盖(与"没传"是两回事)。 */
  model?: string;
  provider?: string;
  enabled?: boolean;
}

/**
 * 写动作闭集。**枚举而非透传** —— panel 只认这六个 action 和它们声明的键,
 * 多一个未知键直接 400,轮不到 Brain 去判断。
 */
export type CronActionRequest =
  | {
      action: "cron.create";
      prompt: string;
      schedule: string;
      name?: string;
      deliver?: string;
      skills?: string[];
      model?: string;
      provider?: string;
    }
  | { action: "cron.update"; job_id: string; updates: CronUpdatableFields }
  | { action: "cron.delete"; job_id: string }
  | { action: "cron.pause"; job_id: string; reason?: string }
  | { action: "cron.resume"; job_id: string }
  | { action: "cron.run"; job_id: string };

export const CRON_ACTIONS = [
  "cron.create", "cron.update", "cron.delete", "cron.pause", "cron.resume", "cron.run",
] as const;

export type CronAction = (typeof CRON_ACTIONS)[number];
