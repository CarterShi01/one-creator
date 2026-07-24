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

export type LoadResult =
  | { ok: true; snap: Snapshot; ageMinutes: number; stale: boolean }
  | { ok: false; error: string };

/** 超过这个分钟数就认为 dumper 可能死了(cron 是 10 分钟一轮)。 */
export const STALE_AFTER_MIN = 30;

export async function loadSnapshot(): Promise<LoadResult> {
  const p = snapshotPath();
  try {
    const raw = await fs.readFile(p, "utf-8");
    const snap = JSON.parse(raw) as Snapshot;
    const age = (Date.now() - new Date(snap.generated_at).getTime()) / 60000;
    return { ok: true, snap, ageMinutes: age, stale: age > STALE_AFTER_MIN };
  } catch (e) {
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
