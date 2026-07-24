/**
 * 快照读取层 —— 契约见 PLAN.md §4.1。
 *
 * Phase 1 面板【只读】:它读 bus 上 `brain` 分支的 latest.json,不回连私域、不持任何私域凭据。
 * 部署时 bus 是一份定时 pull 的工作副本;本地开发时指向同级的 oc-cockpit-bus 即可。
 */
import { promises as fs } from "fs";
import path from "path";

export type SourceMeta = { ok: boolean; fetched_at: string; error: string | null };
export type Card = {
  id: number | string;
  title: string | null;
  assignee: string | null;
  status: string | null;
  priority: number | null;
};
export type QueueItem = {
  id: string;
  kind: string;
  severity: "high" | "medium" | "low" | string;
  summary: string;
  evidence_ref: string;
  action_ref: string;
  guide: string;
};
export type HealthComponent = {
  name: string;
  layer: string | null;
  area: string | null;
  critical: boolean;
  state: "ok" | "red" | "skip" | string;
  detail: string;
};

export type Snapshot = {
  schema_version: number;
  generated_at: string;
  generator: string;
  /** 样本数据标记 —— 有它就必须在界面上显著提示,绝不能让假数据看起来像真的 */
  is_fixture?: boolean;
  applied_intents: string[];
  sources: Record<string, SourceMeta>;
  focus: { main_thread: string; week_top: string[]; not_doing: string[] };
  decision_queue: QueueItem[];
  work_pipeline: {
    board: string | null;
    cursor: number;
    ready: Card[];
    running: Card[];
    blocked: Card[];
    recent_events: Array<Record<string, unknown>>;
  };
  cost: Record<string, unknown>;
  health: { components: HealthComponent[]; summary: { total: number; red: number; critical_red: number } };
  learning: { memory: Array<Record<string, unknown>>; notebook: Array<Record<string, unknown>> };
  team: { roster: Array<Record<string, unknown>> };
  opportunity: unknown[];
};

/** 默认指向同级的 bus 工作副本;部署时用 OC_BUS_SNAPSHOT 覆盖。 */
function snapshotPath(): string {
  return (
    process.env.OC_BUS_SNAPSHOT ||
    path.join(process.cwd(), "..", "..", "..", "oc-cockpit-bus", "brain", "latest.json")
  );
}

/**
 * 开发期的满数据样本 —— 让第一屏的设计**可评估**(真实快照里多数源常常是空的)。
 *
 * 只在非 production 下回落,且样本自带 `is_fixture`,界面必须显著标注。
 * 生产环境绝不回落:读不到就是读不到,宁可报错也不能拿样本冒充真相。
 */
function fixturePath(): string {
  return path.join(
    process.cwd(), "..", "..", "..", "one-creator", "dumper", "fixtures", "populated.json"
  );
}

export type LoadResult =
  | { ok: true; snap: Snapshot; ageMinutes: number; stale: boolean }
  | { ok: false; error: string };

/** 超过这个分钟数就认为 dumper 可能死了(cron 是 10 分钟一轮)。 */
export const STALE_AFTER_MIN = 30;

async function readAt(p: string): Promise<LoadResult> {
  const raw = await fs.readFile(p, "utf-8");
  const snap = JSON.parse(raw) as Snapshot;
  const age = (Date.now() - new Date(snap.generated_at).getTime()) / 60000;
  return { ok: true, snap, ageMinutes: age, stale: age > STALE_AFTER_MIN };
}

export async function loadSnapshot(): Promise<LoadResult> {
  const p = snapshotPath();
  try {
    return await readAt(p);
  } catch (e) {
    if (process.env.NODE_ENV !== "production" && !process.env.OC_BUS_SNAPSHOT) {
      try {
        return await readAt(fixturePath()); // 开发期回落到样本(自带 is_fixture 标记)
      } catch {
        /* 样本也没有就落到下面报错 */
      }
    }
    return { ok: false, error: `${(e as Error).message}(路径:${p})` };
  }
}

/** 失联的源 —— 面板必须显式标出,不能让空数据看起来像"一切正常"。 */
export function deadSources(snap: Snapshot): string[] {
  return Object.entries(snap.sources || {})
    .filter(([, v]) => !v.ok)
    .map(([k]) => k);
}

export function fmtAge(min: number): string {
  if (min < 1) return "刚刚";
  if (min < 60) return `${Math.round(min)} 分钟前`;
  const h = min / 60;
  if (h < 24) return `${Math.round(h)} 小时前`;
  return `${Math.round(h / 24)} 天前`;
}
