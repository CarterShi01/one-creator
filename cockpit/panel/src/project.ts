import type {
  AreaCard,
  CockpitSnapshot,
  GoalCard,
  InfraCapability,
  InfraCategory,
  InfraGroup,
  MessageAction,
  MessageItem,
  ProjectCard,
  ProjectGroup,
  ProjectInstance,
  Ref,
  Severity,
  TeamHealthItem,
	  TeamPortal,
	  TeamResourceDraft,
	  TeamRole,
  TeamResource,
  TeamSummary,
} from "../../contract/cockpit.js";
import type { RunProjection, RunState } from "../../contract/run.js";
import type { RecordProjection } from "../../contract/receipt.js";
import type {
  AreaRecord,
  PendingItemSource,
  SourceSnapshot,
  DecisionItem,
  HealthComponent,
  InfraAtom,
  ProjectRecord,
  IndexEntry,
} from "../../contract/snapshot.js";
import type { Intent } from "../../contract/intent.js";
import { buildBoardGraphs, buildBoards, buildCronJobs } from "./board.js";
import { buildWorkItems } from "./work-items.js";

/**
 * The projection layer: private snapshot (organized by truth source) → read
 * model (organized by the founder's attention).
 *
 * This step is context compilation: the same facts, cut to the receiver's
 * absorption limit with intent most salient. The constant-size law is held by
 * the frontend; this layer only normalizes units, pre-sorts by severity, and
 * projects without fabricating data. A field missing from the snapshot stays
 * empty or omitted, handled by the frontend's empty state — never guessed,
 * never filled with a fake value.
 */

// ── Vocabulary mapping between the infra view's keys and the contract's enum ──
const CATEGORY_LABEL: Record<string, InfraCategory> = {
  machine: "机器",
  hand: "手",
  hardware: "硬件",
  mechanism: "机制",
  account: "账号",
};

const CATEGORY_ORDER: InfraCategory[] = ["机器", "手", "机制", "硬件", "账号"];

const DOMAIN_LABEL: Record<string, string> = {
  scheduling: "调度·编排",
  "knowledge-storage": "知识·存储",
  "io-access": "接入·IO",
  routing: "路由·调用",
  "runtime-substrate": "运行时基底",
};

const RANK: Record<Severity, number> = { critical: 3, high: 2, info: 1, ok: 0 };

// ── Private-path fallback redaction ───────────────────────────────────────
//
// The primary fix lives on the private side; this is the last line of defence.
// It exists because the same class of leak has recurred: relying on every
// upstream field remembering to sanitize is an assumption that has failed
// twice. This layer is the last controllable point before content leaves this
// machine into the browser and into LLM request bodies.
//
// A fallback does not replace the primary fix — dirty data would still sit on
// the public bus otherwise. This only guarantees it is never forwarded again
// from here.
//
// The last two path segments are kept rather than redacting the whole thing:
// the founder still needs to tell which directory the problem is in — bandwidth
// first, without redacting the signal itself.
const PRIVATE_PATH = /(?:\/home\/[^\s"'，。;:]+|\/root\/[^\s"'，。;:]+|[A-Za-z]:\\Users\\[^\s"'，。;:]+)/g;

function redactPaths(s: string): string {
  return s.replace(PRIVATE_PATH, (m) => {
    const parts = m.split(/[/\\]/).filter(Boolean);
    return `…/${parts.slice(-2).join("/")}`;
  });
}

/** Recursively redact the read-model as a fallback. The snapshot is only tens of
 * KB, so walking the whole tree costs nothing measurable. */
function redact<T>(value: T): T {
  if (typeof value === "string") return redactPaths(value) as T;
  if (Array.isArray(value)) return value.map(redact) as T;
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, redact(v)])) as T;
  }
  return value;
}

export function project(snap: SourceSnapshot, pending: Intent[] = []): CockpitSnapshot {
  const messages = buildMessages(snap);
  const goals = buildGoals(snap, messages);
  const areas = buildAreas(snap, messages, goals);

  return redact({
    generated_at: snap.generated_at,
    refreshed_by: snap.generator?.includes("dumper") ? "dumper" : "manual",
    sources: Object.fromEntries(
      Object.entries(snap.sources ?? {}).map(([k, v]) => [
        k,
        v.error ? { ok: v.ok, detail: v.error } : { ok: v.ok },
      ]),
    ),
    focus: buildFocus(snap, areas, goals),
    messages,
    workitems: buildWorkItems(snap),
    runs: buildRuns(snap),
    runners: Array.isArray(snap.runners) ? snap.runners : null,
    // The panorama passes through untouched. Unreachable stays null rather than
    // becoming an empty panorama: "we cannot see the machines" and "no seat is
    // doing anything" look identical once flattened, and only one of them should
    // ever calm anyone down.
    activity: snap.activity ?? null,
    records: buildRecords(snap),
    board_graphs: buildBoardGraphs(snap),
    boards_detail: buildBoards(snap),
    // the notebook index passes through directly. Unreachable is not the same as
    // empty — the same discipline as notebookInbox(): reporting [] as "checked and
    // there is none" fabricates a fact, so anything not an array becomes null.
    notebook: Array.isArray(snap.learning?.notebook) ? snap.learning.notebook : null,
    memory: snap.memory ?? (Array.isArray(snap.learning?.memory)
      ? { global: [], projects: snap.learning.memory, current: null }
      : null),
    desk: snap.desk ?? null,
    storage: snap.storage ?? null,
    cron: buildCronJobs(snap),
    areas,
    goals,
    projects: buildProjects(snap, messages),
    team: buildTeam(snap),
    infra: buildInfra(snap),
    // structural problems in the declaration layer, projected separately from
    // infra[].health (runtime red), never merged
    infraFindings: snap.infra?.findings ?? [],
    intents: buildIntents(snap, pending),
  });
}

export function buildRecords(snap: SourceSnapshot): RecordProjection[] | null {
  if (snap.records == null) return null;
  return snap.records.map((raw) => ({
    receipt_id: raw.receipt_id,
    type: raw.type,
    at: raw.timestamp,
    actor: raw.actor,
    outcome: raw.outcome,
    targets: raw.target_refs.map(asRef),
    evidence: raw.evidence_refs.map(asRef),
    ...(raw.memory_ref ? { memory: asRef(raw.memory_ref) } : {}),
  }));
}

const RUN_EVENT_LABEL: Record<string, string> = {
  status: "状态更新",
  completed: "已完成",
  done: "已完成",
  blocked: "被阻塞",
  fail: "执行失败",
  discovery: "发现跨界事项",
  signal: "手已回报",
};

export function buildRuns(snap: SourceSnapshot): RunProjection[] | null {
  if (snap.runs == null) return null;

  return snap.runs.map((raw) => {
    const state: RunState = raw.status === "blocked"
      ? "needs_human"
      : raw.status === "running" && raw.holder === "external"
        ? "waiting_external"
        : raw.status === "running" || raw.status === "ready"
          ? "running"
          : "unknown";
    const href = `kanban://${raw.board}/${raw.card_id}`;
    return {
      source: {
        authority: "backlog",
        card_id: raw.card_id,
        run_id: raw.run_id,
        board: raw.board,
      },
      title: raw.title,
      state,
      holder: raw.holder,
      native_status: raw.status,
      ...(raw.assignee ? { assignee: raw.assignee } : {}),
      depends_on: raw.depends_on,
      unlocks: raw.unlocks ?? [],
      last_event: raw.last_event
        ? {
            id: String(raw.last_event.id),
            kind: raw.last_event.kind,
            at: raw.last_event.created_at,
            summary: RUN_EVENT_LABEL[raw.last_event.kind] ?? raw.last_event.kind,
            evidence: { label: `卡 ${raw.card_id} 事件 ${raw.last_event.id}`, href },
          }
        : null,
      evidence: [{ label: `kanban://${raw.board}/${raw.card_id}`, href }],
    };
  });
}

// ── The goals channel, split into two altitudes ─────────────────────────

/** Whether the horizon has passed. Format YYYY-Qn or YYYY-MM-DD; unparseable →
 * false, so nothing is falsely reported. */
export function horizonExpired(h: string | undefined, today = new Date()): boolean {
  if (!h) return false;
  const d = today.toISOString().slice(0, 10);
  const q = /^(\d{4})-Q([1-4])$/.exec(h);
  if (q) {
    const end = { "1": "-03-31", "2": "-06-30", "3": "-09-30", "4": "-12-31" }[q[2]]!;
    return d > q[1] + end;
  }
  return /^\d{4}-\d{2}-\d{2}$/.test(h) ? d > h : false;
}

/**
 * Area card projection: the denominator of attention.
 *
 * `actual_share`/`mismatch`/`level`/`basis` are always computed by the private
 * side into the snapshot and never recomputed here — thresholds and weights
 * live in a private-side file, and a frontend copy would be a second truth that
 * inevitably drifts when the threshold changes. Their absence yields all-null,
 * and the frontend displaying "—" is the correct display, not a defect.
 *
 * `objects_backed` is the one thing this layer computes itself, deliberately:
 * it is not a metric but a structural fact (this domain declared first-class
 * objects but has zero live projects). Computing it needs only two keys already
 * in the snapshot, with no risk of a second truth source.
 */
export function buildAreas(
  snap: SourceSnapshot,
  messages: MessageItem[],
  goals: GoalCard[],
): AreaCard[] {
  const recs = snap.areas;
  if (!recs) {
    if (snap.sources?.areas?.ok) throw new Error("Area 源自报 ok 但缺少顶层 areas");
    return [];
  }

  const projects = (snap.projects ?? []).filter((project) => project.status !== "archived");

  return recs.map((a) => {
    const mine = projects.filter((p) => p.area === a.slug).map((p) => p.slug);
    const myGoals = goals.filter((g) => g.area === a.slug);
    const objects = a.objects ?? [];

    // whether a first-class object has an implementation means whether a project
    // under this domain implements it; a domain declaring no objects is not a gap
    // yet, so it defaults to true
    const objectsBacked = objects.length === 0 || mine.length > 0;

    // attention takes the max of three sources: inferred from messages, an
    // expired goal underneath, or a declared object with no implementation
    const related = messages.filter((m) => m.evidence_ref.href.includes(`/area/${a.slug}/`));
    const worst = related.reduce<MessageItem | null>(
      (acc, m) => (acc == null || RANK[m.severity] > RANK[acc.severity] ? m : acc),
      null,
    );
    const local = localAreaGap(a, myGoals, mine, objectsBacked);
    const attention =
      worst && (!local || RANK[worst.severity] >= RANK[local.severity])
        ? { severity: worst.severity, note: worst.summary }
        : local;

    return {
      slug: a.slug,
      title: a.title,
      why: requiredText(a.why, `area:${a.slug}.why`),
      standard: requiredText(a.standard, `area:${a.slug}.standard`),
      budget: a.budget,
      actual_share: null,
      mismatch: null,
      level: null,
      basis: null,
      status: a.status,
      objects,
      objects_backed: objectsBacked,
      goals: myGoals.map((g) => g.slug),
      projects: mine,
      ...(attention ? { attention } : {}),
    };
  });
}

/**
 * Locally decidable gaps for the area layer, independent of any computed
 * snapshot field, looking only at declarations and today.
 *
 * These must surface even if the messages pipeline and private-side share
 * computation are both unwired. They are all structural gaps (declared but with
 * no landing point), not metrics, so computing them here does not violate the
 * "share is always computed privately" discipline.
 */
function localAreaGap(
  a: AreaRecord,
  myGoals: GoalCard[],
  projects: string[],
  objectsBacked: boolean,
): { severity: Severity; note: string } | undefined {
  if (a.status !== "active") return undefined;
  const expired = myGoals.filter((g) => g.status === "active" && g.horizon_expired);
  if (expired.length) {
    return {
      severity: "high",
      note: `${expired.length} 个目标已过期 —— 续期 / 换目标 / 归档,三选一`,
    };
  }
  const live = myGoals.filter((g) => g.status === "active");
  if (a.budget > 0 && live.length === 0) {
    return {
      severity: "high",
      note: `占着 ${a.budget}% 配额却没有活目标 —— 要么给它一个目标,要么把配额让出来`,
    };
  }
  if (!objectsBacked) {
    return {
      severity: "info",
      note: `声明了 ${(a.objects ?? []).join(" / ")} 但没有项目在做 —— 只有名字,没有底座`,
    };
  }
  if (a.budget > 0 && projects.length === 0) {
    return { severity: "info", note: "有配额但一个项目都没挂 —— 这个域现在是空转的" };
  }
  return undefined;
}

/**
 * Goal card projection. A goal no longer carries budget/share/misallocation —
 * those belong to the area layer. A goal only answers what this season should
 * achieve, whether it is due, and whether any project is working it.
 */
export function buildGoals(snap: SourceSnapshot, messages: MessageItem[]): GoalCard[] {
  const recs = snap.goals;
  if (!recs) {
    if (snap.sources?.goals?.ok) throw new Error("Goal 源自报 ok 但缺少顶层 goals");
    return [];
  }

  const projectsOf = (g: string) =>
    (snap.projects ?? []).filter((p) => p.status !== "archived"
      && (p.goals ?? []).includes(g)).map((p) => p.slug);

  return recs.map((g) => {
    const expired = horizonExpired(g.horizon);
    const mine = projectsOf(g.slug);

    // attention takes the max of two sources: inferred from messages (as with
    // ProjectCard), and a locally derived gap. The second is deliberate — an
    // expired goal must surface even if the messages pipeline is unwired, since
    // it is the goal layer's only field that actively seeks the founder out.
    const related = messages.filter((m) => m.evidence_ref.href.includes(`/goal/${g.slug}/`));
    const worst = related.reduce<MessageItem | null>(
      (acc, m) => (acc == null || RANK[m.severity] > RANK[acc.severity] ? m : acc),
      null,
    );
    let local: { severity: Severity; note: string } | undefined;
    if (g.status === "active" && expired) {
      local = { severity: "high", note: `horizon ${g.horizon} 已过 —— 续期 / 改判据 / 归档,三选一` };
    } else if (g.status === "active" && mine.length === 0) {
      local = { severity: "info", note: "没有任何项目在做它 —— 只在嘴上的目标" };
    }
    const attention =
      worst && (!local || RANK[worst.severity] >= RANK[local.severity])
        ? { severity: worst.severity, note: worst.summary }
        : local;

    return {
      slug: g.slug,
      title: g.title,
      why: requiredText(g.why, `goal:${g.slug}.why`),
      area: g.area,
      horizon: g.horizon,
      success: requiredStrings(g.success, `goal:${g.slug}.success`),
      horizon_expired: expired,
      status: g.status,
      projects: mine,
      ...(attention ? { attention } : {}),
    };
  });
}

/**
 * The focus banner, demoted from an independent truth to a derived projection
 * of the attention chain.
 *
 * The net benefit: eliminating a second truth source, since the banner cannot
 * disagree with the area/goal layers — it is just a view of them. The main
 * thread now takes the highest-quota active area's nearest-horizon active goal;
 * each altitude contributes half — the area answers what matters most, the goal
 * answers what that means this season.
 *
 * Off by default. Migration discipline: display side by side for a week to
 * confirm the derived result reads well before flipping the default, since the
 * existing focus is hand-written and switching outright would change the
 * banner abruptly.
 */
export function buildFocus(
  snap: SourceSnapshot,
  areas: AreaCard[],
  goals: GoalCard[],
): CockpitSnapshot["focus"] {
  const manual = {
    mainline: snap.focus?.main_thread ?? "",
    weekly: snap.focus?.week_top ?? [],
    notdoing: snap.focus?.not_doing ?? [],
  };
  if (process.env.OC_FOCUS_DERIVED !== "1") return manual;
  if (areas.length === 0 && goals.length === 0) return manual;

  const liveGoals = goals.filter((g) => g.status === "active");
  const byHorizon = (a: GoalCard, b: GoalCard) =>
    String(a.horizon ?? "9999").localeCompare(String(b.horizon ?? "9999"));

  // the highest-quota active area, ties broken by slug for stable ordering, so
  // the banner does not jump on every refresh
  const topArea = [...areas]
    .filter((a) => a.status === "active")
    .sort((a, b) => b.budget - a.budget || a.slug.localeCompare(b.slug))[0];

  const inTop = topArea ? liveGoals.filter((g) => g.area === topArea.slug) : [];
  const main = [...(inTop.length ? inTop : liveGoals)].sort(byHorizon)[0];

  return {
    mainline: main?.title ?? topArea?.title ?? "",
    weekly: (main?.projects ?? topArea?.projects ?? []).slice(0, 3),
    // not-doing means a paused or archived area — that is what "not touching this
    // for now" means — plus abandoned goals
    notdoing: [
      ...areas.filter((a) => a.status !== "active").map((a) => a.title),
      ...goals.filter((g) => g.status === "dropped").map((g) => g.title),
    ],
  };
}

// ── The message deck ──────────────────────────────────────────────────────

function buildMessages(snap: SourceSnapshot): MessageItem[] {
  // pending items sort first: they are the only kind with an explicit closed set
  // of actions, everything else is "go take a look". The inbox splits by
  // actionability, and this gives it real actions.
  const out: MessageItem[] = [
    ...(snap.pending ?? []).map(fromPending),
    ...(snap.decision_queue ?? []).map(fromDecision),
    ...(snap.health?.components ?? []).filter((c) => c.state === "red").map(fromHealthRed),
    ...deadProbes(snap),
    ...notebookInbox(snap),
  ];
  // the backend already pre-sorts by severity descending; the frontend re-sorts defensively
  return out.sort((a, b) => RANK[b.severity] - RANK[a.severity]);
}

/**
 * A pending item → a decidable message. This is half of the cockpit's two
 * interaction trigger points.
 *
 * `actions` is now populated, and this is its only source. The renderer POSTs
 * `endpoint` plus `payload` back to /api/board/action.
 *
 * Never wire `agent_run_*` in here: that would bypass the single truth (the
 * board), and the hand-facing surface would not see the same result, splitting
 * the two into different truths.
 */
function fromPending(p: PendingItemSource): MessageItem {
  const what = p.tool_call?.title ? `：${p.tool_call.title}` : "";
  const actions: MessageAction[] =
    p.kind === "permission"
      ? p.options.map((o, i) => ({
          label: o.name || o.optionId,
          // used only to pick UI styling; semantics live in optionId
          kind: o.kind.startsWith("allow") ? "approve" : "reject",
          primary: i === 0,
          endpoint: "/api/board/action",
          payload: {
            action: "board.respond",
            board: p.board,
            task_id: p.card,
            request_id: p.request_id,
            option_id: o.optionId,
          },
        }))
      : [{
          label: "回答",
          kind: "approve",
          primary: true,
          endpoint: "/api/board/action",
          payload: {
            action: "board.respond",
            board: p.board,
            task_id: p.card,
            request_id: p.request_id,
          },
          // an `input` kind needs typed text; the UI opens a text box and adds it to the payload
          needsText: true,
        }];
  return {
    id: `hitl-${p.board}-${p.card}-${p.request_id}`,
    // someone blocked waiting on you is blocking progress right now; always critical
    severity: "critical",
    group: "decision",
    summary: `「${p.card_title || p.card}」等你${p.kind === "permission" ? "放行" : "回话"}${what}`,
    evidence_ref: { label: `kanban://${p.board}/${p.card}`, href: `kanban://${p.board}/${p.card}` },
    guide: p.question || undefined,
    actions,
  };
}

function fromDecision(d: DecisionItem): MessageItem {
  const severity: Severity =
    d.kind === "hard_gate" ? "critical" : d.severity === "high" ? "high" : d.severity === "medium" ? "info" : "ok";

  return {
    id: d.id,
    severity,
    group: "decision",
    summary: d.summary,
    evidence_ref: asRef(d.evidence_ref),
    action_ref: d.action_ref ? asRef(d.action_ref) : undefined,
    guide: d.guide,
    // a Message keeps only an event pointer; a card's limited actions live in the
    // on-demand detail drawer, never duplicated as a second state surface on the message card
  };
}

function fromHealthRed(c: HealthComponent): MessageItem {
  return {
    id: `infra-${c.name}`,
    severity: c.critical ? "critical" : "high",
    group: "infra",
    summary: `${c.name} 体检为红:${c.detail || "无详情"}`,
    evidence_ref: { label: "infra declarations", href: "repo://one-creator/oc_app/domains/infra/infrastructure/declaration_data/core" },
    guide: "按 Infra core 对象的 recovery.how 恢复;恢复后本条自动消失",
    origin: { kind: "infra", slug: c.name, label: c.area || c.layer || "基础设施" },
  };
}

/** A dead probe — never an error, but a person should know a signal is missing. */
function deadProbes(snap: SourceSnapshot): MessageItem[] {
  const probes = (snap.cost as { _probes?: Record<string, boolean> })?._probes ?? {};
  return Object.entries(probes)
    .filter(([, alive]) => !alive)
    .map(([name]) => ({
      id: `cost-probe-${name}`,
      severity: "info" as Severity,
      group: "cost" as const,
      summary: `${name} 成本探头无产出,成本视图缺这一路`,
      evidence_ref: { label: `probe:${name}`, href: `repo://one-creator/team/governance/usage` },
      guide: "要么接活探头,要么把它从口径里显式摘掉 —— 别让它长期半死不活",
    }));
}

/**
 * Notebook inbox backlog.
 *
 * This detects residue rather than nagging on a schedule: a scheduled reminder
 * is illegal on an exception-first deck, since `summary` answers why this needs
 * looking at now, and "because it's Friday" is not a reason — such a message
 * gets ignored, and an ignored message drags the whole deck's credibility down.
 * So the trigger is a fact the system can already see: N thoughts were
 * captured, none organized yet — an objective residue, not a calendar.
 *
 * Notebook is a first-class Authority, so its origin points there rather than
 * inventing a live Project. The right way to add notebook is to let its exceptions
 * enter the message stream, not to open it a dedicated channel — unbounded
 * content poured into bounded bandwidth is a positioning inversion.
 *
 * It is always `info` and never escalates. Of the three signal tiers
 * (backlog, judgement lost without a trace, repeated mistakes), backlog is the
 * weakest — it only says something is unorganized, not that a judgement was
 * lost. What is genuinely valuable is a failure repeating for the third time
 * with no conclusion findable in notes, which needs cross-referencing receipts
 * and run logs, not yet built. Until then, this must never occupy `decision`
 * or escalate to high — a weak signal grabbing attention is worse than no
 * signal.
 */
const NOTEBOOK_INBOX_THRESHOLD = 5;

function notebookInbox(snap: SourceSnapshot): MessageItem[] {
  const entries = snap.learning?.notebook;
  // null means the source is unreachable. Unreachable is not empty — reporting
  // "0 backlogged" as "checked and there is none" fabricates a fact.
  if (!Array.isArray(entries)) return [];

  const pending = entries.filter((entry) => {
    const name = typeof entry.name === "string" ? entry.name : "";
    return name.startsWith("inbox/");
  }).length;

  if (pending < NOTEBOOK_INBOX_THRESHOLD) return [];

  return [{
    id: "notebook-inbox-backlog",
    severity: "info",
    group: "digest",
    summary: `笔记收件箱积压 ${pending} 条,还没归档`,
    evidence_ref: { label: "notebook/inbox", href: "notebook://inbox" },
    // a reminder must be actionable on the spot, or its cost exceeds what it saves and it gets ignored
    action_ref: { label: "去行动面", href: "/?v=act" },
    guide: "交给 Notebook Authority 的园丁/编辑能力归档(fleeting → permanent),或在行动面继续接新的",
    origin: { kind: "notebook", slug: "notebook", label: "笔记" },
  }];
}

// ── The project domain ──────────────────────────────────────────────────

/**
 * The project domain, grouped by area, no longer by category. The grouping key
 * should be attention-chain ownership (whose quota this project draws from),
 * while category answers what type of project this is — an attribute, not
 * ownership. The frontend may still slice by category/division/substrate/
 * exposure as a lens, not as truth.
 */
function buildProjects(snap: SourceSnapshot, messages: MessageItem[]): ProjectGroup[] {
  const groups = new Map<string, ProjectCard[]>();
  const areaTitle = new Map((snap.areas ?? []).map((a) => [a.slug, a.title]));

  for (const rec of (snap.projects ?? []).filter((project) => project.status !== "archived")) {
    const card = toProjectCard(rec, snap, messages);
    // no area means the declaration layer never attributed it; never guess or
    // place it under some area — it forms its own unattributed group, which is
    // itself a gap card
    const key = card.area ?? "未归属";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(card);
  }

  return [...groups.entries()].map(([key, projects]) => ({
    key,
    label: areaTitle.get(key) ?? key,
    projects,
  }));
}

/**
 * Which boards this project occupies: its project board plus every active
 * WorkItem's board under it. Shares its concept and data source with the
 * brain-side pickup boards, so the two never drift. Terminal work
 * (accepted/canceled) does not count — its board has left every hot path.
 */
function projectBoards(rec: ProjectRecord, snap: SourceSnapshot, base: string): string[] {
  const out = new Set<string>([base]);
  for (const item of snap.workitems ?? []) {
    if (item.business_status === "accepted" || item.business_status === "canceled") continue;
    if (item.project_ref !== `project://${rec.slug}`) continue;
    const slug = typeof item.board_ref === "string" && item.board_ref.startsWith("kanban://")
      ? item.board_ref.slice("kanban://".length)
      : "";
    if (slug) out.add(slug);
  }
  return [...out];
}

function toProjectCard(
  rec: ProjectRecord,
  snap: SourceSnapshot,
  messages: MessageItem[],
): ProjectCard {
  // The board sliced by project uses snap.boards.
  //
  // This project's active boards must be counted in too. With one board per
  //   WorkItem, active cards live on wi_* boards, and taking only the project's
  //   own board name once made running/blocked/ready always show 0 and the
  //   project domain badge never light up — while the project genuinely had work
  //   running. The board set is now computed live from snap.workitems, sharing
  //   its source with the brain-side board lookup, with no separate index.
  //
  // Three flavours of "unavailable" still stay distinct from "genuinely 0",
  //   all as null: snap.boards === null (unreachable), no board in the snapshot
  //   at all, and snap.boards === undefined (source never provided this contract).
  const board = rec.board ?? rec.slug;
  const boards = projectBoards(rec, snap, board);
  const states = snap.boards === undefined
    ? undefined
    : boards.map((b) => snap.boards?.[b]).filter((b): b is NonNullable<typeof b> => b != null);

  const counts: Pick<ProjectCard, "running" | "blocked" | "ready"> =
    states != null && states.length > 0
      ? {
          running: states.reduce((n, b) => n + b.running.length, 0),
          blocked: states.reduce((n, b) => n + b.blocked.length, 0),
          ready: states.reduce((n, b) => n + b.ready.length, 0),
        }
      : { running: null, blocked: null, ready: null };

  // attention likewise: a message's evidence carries the card's own board
  // (possibly wi_*), and matching only the project board would leave the badge
  // never lighting up
  const related = messages.filter((m) =>
    boards.some((b) => m.evidence_ref.href.includes(`/${b}/`)));
  const worst = related.reduce<MessageItem | null>(
    (acc, m) => (acc == null || RANK[m.severity] > RANK[acc.severity] ? m : acc),
    null,
  );

  const memoryRefs = projectMemoryRefs(
    snap.memory?.projects ?? snap.learning?.memory ?? [], rec.slug,
  );
  const resourceRefs = projectResourceRefs(snap.learning?.resources ?? [], rec.slug);

  return {
    slug: rec.slug,
    title: rec.title || rec.slug,
    category: rec.category || "未分类",
    area: rec.area,
    substrate: rec.substrate ?? "t0",
    // the declaration layer's routing surface, the most important line on a
    // project card
    description: rec.description,
    division: rec.division,
    exposure: rec.exposure,
    board: rec.board,
    attention: worst ? { severity: worst.severity, note: worst.summary } : undefined,
    ...counts,
    // instances belong to the project; an unwired source is undefined, left
    // empty rather than guessed or faked
    instances: rec.instances?.map((i) => ({
      kind: (["cron", "workflow", "hand", "card"].includes(i.kind) ? i.kind : "card") as ProjectInstance["kind"],
      name: i.name,
      state: (["running", "blocked", "ready", "dead"].includes(i.state) ? i.state : "ready") as ProjectInstance["state"],
      detail: i.detail,
    })),
    // The intent graph index (ADR 0109).
    //
    // Three distinct upstream states collapse to exactly two rendered ones,
    // and the collapse is deliberate: the whole source being unreachable and
    // this one project's graph failing to read are both "can't know" (null),
    // while an entry that is actually present is the only thing allowed to
    // mean "confirmed". Never let a missing key become an empty graph — that
    // would render an unbound store as "this project has no intent", the same
    // lie as reporting an unwired board as zero cards.
    project_intent: snap.project_intents == null
      ? null
      : snap.project_intents[rec.slug] ?? null,
    memory_ref: memoryRefs[0],
    memory_refs: memoryRefs.length > 0
      ? memoryRefs
      : undefined,
    resource_refs: resourceRefs.length > 0
      ? resourceRefs
      : undefined,
    goals: rec.goals,
  };
}

function strField(entry: IndexEntry, key: string): string | undefined {
  const value = entry[key];
  return typeof value === "string" && value.trim() ? value.trim() : undefined;
}

function projectMemoryRefs(entries: IndexEntry[], slug: string): Ref[] {
  const refs: Ref[] = [];
  const seen = new Set<string>();
  for (const entry of entries) {
    const entrySlug = strField(entry, "slug") ?? strField(entry, "project");
    const declaredRef = strField(entry, "ref");
    const path = strField(entry, "path") ?? strField(entry, "name") ?? "";
    const belongs = entrySlug === slug || path === `projects/${slug}/memory.md` || path.startsWith(`projects/${slug}/`);
    if (!belongs) continue;

    const rel = path.startsWith(`projects/${slug}/`) ? path.slice(`projects/${slug}/`.length) : "memory.md";
    const href = declaredRef ?? (rel === "memory.md"
      ? `memory://project/${slug}`
      : `project-memory://${slug}/${rel}`);
    if (seen.has(href)) continue;
    seen.add(href);
    refs.push({ label: `projects/${slug}/${rel}`, href });
  }
  return refs;
}

function projectResourceRefs(entries: IndexEntry[], slug: string): Ref[] {
  const refs: Ref[] = [];
  const seen = new Set<string>();
  for (const entry of entries) {
    const project = strField(entry, "project") ?? strField(entry, "slug");
    const scope = strField(entry, "scope");
    const path = strField(entry, "path") ?? strField(entry, "name");
    if (!path || (project && project !== slug)) continue;
    if (!project && scope === "project") continue;
    if (!project && path.startsWith("projects/") && !path.startsWith(`projects/${slug}/`)) continue;

    const href = strField(entry, "ref")
      ?? (project === slug || path.startsWith(`projects/${slug}/`)
        ? `resource://project/${slug}/${path.replace(/^projects\/[^/]+\//, "")}`
        : `resource://common/${path.replace(/^resources\//, "")}`);
    if (seen.has(href)) continue;
    seen.add(href);
    refs.push({ label: path, href });
  }
  return refs.slice(0, 24);
}

// ── The team domain ────────────────────────────────────────────────────

function buildTeam(snap: SourceSnapshot): TeamSummary {
  const roster = snap.team?.roster ?? [];
  const counts = new Map<string, number>();

  for (const r of roster) {
    const division = typeof r.division === "string" ? r.division : null;
    if (division) counts.set(division, (counts.get(division) ?? 0) + 1);
  }

  const portal = buildTeamPortal(snap);
  if (!portal && snap.sources?.team?.ok) {
    throw new Error("Team 源自报 ok 但缺少 team.portal;拒绝降级为角色计数");
  }

  return {
    // when the portal is present it takes priority, since it carries division and the roster index may not
    roles: portal ? portal.stats.roles : roster.length,
    divisions: portal
      ? divisionCounts(portal.roster)
      : [...counts.entries()].sort((a, b) => b[1] - a[1]).map(([key, count]) => ({ key, label: key, count })),
    portal,
  };
}

function requiredText(value: unknown, field: string): string {
  if (typeof value !== "string" || !value.trim()) throw new Error(`${field} 是对象定义必填字段`);
  return value;
}

function requiredStrings(value: unknown, field: string): string[] {
  if (!Array.isArray(value) || value.length === 0 || value.some((item) => typeof item !== "string" || !item.trim())) {
    throw new Error(`${field} 至少需要一条非空判据`);
  }
  return value;
}

function divisionCounts(roles: TeamRole[]): TeamSummary["divisions"] {
  const counts = new Map<string, number>();
  for (const r of roles) counts.set(r.division, (counts.get(r.division) ?? 0) + 1);
  return [...counts.entries()].sort((a, b) => b[1] - a[1]).map(([key, count]) => ({ key, label: key, count }));
}

/**
 * The resource portal projection: a trimmed version of the private-side portal
 * data. Zero binding logic in the frontend is the design's hard rule — selector
 * and inheritance resolution finished at private-side generation time; this
 * only normalizes units (grouping by kind, orphan detection, governance items
 * normalized to severity) and recomputes no binding.
 */
function buildTeamPortal(snap: SourceSnapshot): TeamPortal | undefined {
  const raw = snap.team?.portal;
  if (!raw) return undefined;

  const roster: TeamRole[] = (raw.roles ?? []).map((r) => {
    const groups = Object.entries(r.resources ?? {})
      .map(([kind, names]) => ({ kind, names: names ?? [] }))
      .filter((g) => g.names.length > 0)
      .sort((a, b) => b.names.length - a.names.length);

    return {
      name: r.name,
      division: r.division || "未分组",
      hand: r.hand || "未指定",
      project: r.project && r.project !== "*" ? r.project : undefined,
      is_orchestrator: r.is_orchestrator === true,
      does: r.does ?? "",
      resources: groups,
      resource_count: groups.reduce((n, g) => n + g.names.length, 0),
    };
  });

  const resources: TeamResource[] = (raw.resources ?? []).map((x) => {
    const consumers = x.consumers ?? x.consumers_direct ?? [];
    return {
      name: x.name,
      kind: x.kind || "未分类",
      does: x.does ?? undefined,
      source: x.source ?? undefined,
      division: typeof x.labels?.division === "string" ? x.labels.division : undefined,
      consumers,
      inherited: x.consumers_inherited ?? [],
      orphan: consumers.length === 0,
    };
  });

	  return {
	    stats: {
	      roles: raw.stats?.roles ?? roster.length,
	      resources: raw.stats?.resources ?? resources.length,
      by_kind: Object.entries(raw.stats?.by_kind ?? kindTally(resources))
        .map(([kind, count]) => ({ kind, count }))
        .sort((a, b) => b.count - a.count),
	      marketplaces: raw.stats?.marketplaces ?? 0,
	      pending_drafts: raw.stats?.pending_drafts ?? raw.drafts?.length ?? 0,
	    },
	    roster,
	    resources,
	    drafts: buildTeamDrafts(raw),
	    health: buildTeamHealth(raw),
	  };
	}

function buildTeamDrafts(raw: NonNullable<SourceSnapshot["team"]["portal"]>): TeamResourceDraft[] {
  return (raw.drafts ?? []).map((d) => ({
    draft_id: d.draft_id,
    kind: d.kind || "team_suggestion",
    status: d.status || "pending",
    source: d.source,
    created_at: d.created_at,
    created_by: d.created_by,
    project: d.project,
    role: d.role,
    title: d.title || d.draft_id,
    reason: d.reason || "",
    effect: d.effect,
    name: d.name,
    target_scope: d.target_scope,
    targets: d.targets ?? [],
    legacy: d.legacy,
  }));
}

function kindTally(resources: TeamResource[]): Record<string, number> {
  const out: Record<string, number> = {};
  for (const r of resources) out[r.kind] = (out[r.kind] ?? 0) + 1;
  return out;
}

/**
 * Governance signals all normalize to `info`, deliberately never higher: an
 * orphan resource or a thin description is backlog to clean up, not something
 * blocking you right now. Marking it high would leave the team badge lit
 * permanently, and bandwidth-first costs a diluted critical signal elsewhere.
 */
function buildTeamHealth(raw: NonNullable<SourceSnapshot["team"]["portal"]>): TeamHealthItem[] {
  const h = raw.health ?? {};
  return [
    ...(h.orphans ?? []).map((name) => ({
      kind: "orphan" as const,
      name,
      detail: "0 个角色用它 —— 合并、下线,或给它找个消费者",
      severity: "info" as Severity,
    })),
    ...(h.thin_roles ?? []).map((r) => ({
      kind: "thin_role" as const,
      name: r.name,
      detail: `职责描述只有 ${r.len} 字 —— 路由靠它,太薄会被派错活`,
      severity: "info" as Severity,
    })),
    ...(h.no_desc ?? []).map((name) => ({
      kind: "no_desc" as const,
      name,
      detail: "没有描述 —— 大脑无从判断该不该用它",
      severity: "info" as Severity,
    })),
    ...(h.dup_desc ?? []).map((name) => ({
      kind: "dup_desc" as const,
      name,
      detail: "职责描述与其他条目重复 —— 路由边界不清,应合并或重写",
      severity: "info" as Severity,
    })),
  ];
}

// ── The infra domain ──────────────────────────────────────────────────────

function buildInfra(snap: SourceSnapshot): InfraGroup[] {
  const buckets = snap.infra?.buckets ?? {};
  const byLabel = new Map<InfraCategory, InfraCapability[]>();

  for (const [rawCategory, atoms] of Object.entries(buckets)) {
    const category = CATEGORY_LABEL[rawCategory];
    if (!category) continue; // an unknown bucket is never guessed; it is left undisplayed
    if (!byLabel.has(category)) byLabel.set(category, []);
    byLabel.get(category)!.push(...atoms.map(toCapability));
  }

  return CATEGORY_ORDER.filter((c) => byLabel.has(c)).map((category) => ({
    category,
    items: byLabel.get(category)!,
  }));
}

function toCapability(a: InfraAtom): InfraCapability {
  return {
    name: a.name,
    ref: a.ref,
    title: a.title,
    description: a.description,
    domain: a.domain ? (DOMAIN_LABEL[a.domain] ?? a.domain) : undefined,
    layer: a.layer ?? "",
    platform: a.platform,
    engine: a.engine,
    machine_ref: a.machine_ref,
    status: a.status,
    modes: a.modes,
    declared_in: a.declared_in,
    recover_how: a.recover_how,
    presence: a.presence,
    health: a.health,
    critical: a.critical,
    freshness: typeof a.freshness_hours === "number" ? `${a.freshness_hours}h 前` : undefined,
    expectations: a.expectations ?? [],
    impacted_capabilities: a.impacted_capabilities ?? [],
  };
}

// ── The two-state intent view ──────────────────────────────────────────

function buildIntents(snap: SourceSnapshot, pending: Intent[]): CockpitSnapshot["intents"] {
  const applied = new Set(snap.applied_intents ?? []);

  // only intents in the pending queue are projected. The ack display window is
  // exactly the gap between the private side applying it and the public side
  // dequeueing it: it shows "applied" in that window and disappears once
  // dequeued, since a landed change no longer occupies bandwidth. Deliberately
  // no entry is fabricated for an acked-but-dequeued id — that would mean
  // inventing a target, filling the contract with fake data.
  return pending.map((p) => ({
    id: p.id,
    target: p.target,
    label: intentLabel(p),
    state: (applied.has(p.id) ? "applied" : "submitted") as "applied" | "submitted",
  }));
}

function intentLabel(p: Intent): string {
  // human-facing label: prefer the proposal title, then target/slug, then fall back to id
  if (p.title) return p.title;
  return p.slug ? `${p.target} · ${p.slug}` : p.target;
}

function asRef(raw?: string): Ref {
  return { label: raw ?? "", href: raw ?? "" };
}
