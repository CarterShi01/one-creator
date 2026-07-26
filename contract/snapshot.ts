/**
 * 私域 dumper 产出的 `brain/latest.json` 的形状 —— 面板服务的**输入**契约。
 *
 * 权威源:one-creator `dumper/snapshot.py` + `dumper/whitelist.py`,
 * 文字契约见 `oc-cockpit/PLAN.md` §4.1。
 *
 * 注意这**不是** read-model(§3 的 CockpitSnapshot)。两者刻意不同构:
 * 快照是私域按真相源组织的、metadata-only 的投影;read-model 是按创始人注意力组织的。
 * 中间那一步转换在 `project.ts`,那里正是"上下文编译"发生的地方。
 */

export interface SourceStatus {
  ok: boolean;
  fetched_at?: string | null;
  error?: string | null;
}

export interface BrainSnapshot {
  schema_version: number;
  generated_at: string;
  generator: string;
  applied_intents: string[];
  sources: Record<string, SourceStatus>;

  focus: { main_thread?: string; week_top?: string[]; not_doing?: string[] };

  decision_queue: DecisionItem[];
  work_pipeline: WorkPipeline;
  cost: Record<string, unknown>;
  health: { components: HealthComponent[]; summary?: { total: number; red: number; critical_red: number } };
  infra: { buckets: Record<string, InfraAtom[]> };
  projects: ProjectRecord[];
  learning: { memory: IndexEntry[]; notebook: IndexEntry[] };
  team: { roster: IndexEntry[] };
  opportunity: unknown[];
}

export interface DecisionItem {
  id: string;
  kind: string; // blocked | hard_gate | ...
  severity: string; // high | medium | low
  summary: string;
  evidence_ref?: string;
  action_ref?: string;
  guide?: string;
}

export interface WorkCard {
  id: number;
  title: string;
  assignee?: string;
  status?: string;
  priority?: number;
}

export interface WorkPipeline {
  board?: string | null;
  cursor?: number;
  ready: WorkCard[];
  running: WorkCard[];
  blocked: WorkCard[];
  recent_events: { id: number; card: number; kind: string; created_at: string; need?: string }[];
}

export interface HealthComponent {
  name: string;
  layer?: string;
  area?: string;
  critical: boolean;
  state: "ok" | "red" | "skip";
  detail?: string;
}

/** ADR 0068 能力原子(`infra/ops/infra_view.py` 的读面,经 dumper 白名单裁剪)。 */
export interface InfraAtom {
  name: string;
  category?: string; // machine | hardware | agent | mechanism | account
  domain?: string; // scheduling | knowledge-storage | io-access | routing | runtime-substrate
  layer?: string;
  declared_in?: string;
  recover_how?: string;
  presence: boolean;
  health: "ok" | "red" | "skip";
  health_detail?: string;
  critical: boolean;
  freshness_hours?: number;
}

/** ADR 0004/0005 + 0066 的项目身份索引。 */
export interface ProjectRecord {
  slug: string;
  board?: string;
  title?: string;
  category?: string;
  substrate?: "t0" | "t1" | "t2";
  remote: boolean;
  exposure: "private" | "public";
}

export interface IndexEntry {
  name?: string;
  slug?: string;
  bytes?: number;
  remote?: boolean;
  [k: string]: unknown;
}
