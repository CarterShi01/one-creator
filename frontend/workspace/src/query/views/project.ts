import type {
  FocusFrame,
  InfraCapability,
  InfraCategory,
  InfraGroup,
  ProjectCard,
  ProjectGroup,
  ProjectInstance,
  Severity,
  TeamHealthItem,
	  TeamPortal,
	  TeamResourceDraft,
	  TeamRole,
  TeamResource,
  TeamSummary,
} from "@oc/contract/cockpit";
import type {
  AuthorityReadSet,
  InfraAtom,
  ProjectRecord,
} from "@oc/contract/authority-read";
/**
 * The projection layer: request-scoped authority reads → page models organized
 * around the person's task.
 *
 * This step is context compilation: the same facts, cut to the receiver's
 * absorption limit with intent most salient. The constant-size law is held by
 * the frontend; this layer only normalizes units, pre-sorts by severity, and
 * projects without fabricating data. A field missing from the authority response stays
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
  "knowledge-storage": "Resource·存储",
  "io-access": "接入·IO",
  routing: "路由·调用",
  "runtime-substrate": "运行时基底",
};

// ── Private-path fallback redaction ───────────────────────────────────────
//
// The primary fix lives on the private side; this is the last line of defence.
// It exists because the same class of leak has recurred: relying on every
// upstream field remembering to sanitize is an assumption that has failed
// twice. This layer is the last controllable point before content leaves this
// machine into the browser and into LLM request bodies.
//
// A fallback does not replace the primary fix. It guarantees an unexpected
// authority field is never forwarded from the BFF into a browser response.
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

/** Recursively redact one bounded page response as a final defence. */
export function redactPage<T>(value: T): T {
  if (typeof value === "string") return redactPaths(value) as T;
  if (Array.isArray(value)) return value.map(redactPage) as T;
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, redactPage(v)])) as T;
  }
  return value;
}

/**
 * Focus remains an explicit, small projection. Tags classify Projects but do
 * not silently drive priority, policy, skills, or automation.
 */
export function buildFocus(
  reads: AuthorityReadSet,
): FocusFrame {
  return {
    mainline: reads.focus?.main_thread ?? "",
    weekly: reads.focus?.week_top ?? [],
    notdoing: reads.focus?.not_doing ?? [],
    mainline_ref: reads.focus?.mainline_ref,
    weekly_refs: reads.focus?.weekly_refs,
  } as FocusFrame;
}

// ── The project domain ──────────────────────────────────────────────────

/**
 * Build one deterministic hierarchy. Parent is structure; types are required
 * Team Role contracts; tags remain inert classification. A missing/invisible parent yields a restricted root rather
 * than inventing a second Scope object.
 */
export function buildProjects(reads: AuthorityReadSet): ProjectGroup[] {
  const cards = (reads.projects ?? [])
    .filter((project) => project.status !== "archived")
    .map((project) => toProjectCard(project, reads));
  const bySlug = new Map(cards.map((project) => [project.slug, project]));
  const children = new Map<string, ProjectCard[]>();
  for (const project of cards) {
    if (!project.parent || !bySlug.has(project.parent)) continue;
    children.set(project.parent, [...(children.get(project.parent) ?? []), project]);
  }
  for (const rows of children.values()) rows.sort((a, b) => a.slug.localeCompare(b.slug));
  const roots = cards.filter((project) => !project.parent || !bySlug.has(project.parent))
    .sort((a, b) => a.slug.localeCompare(b.slug));
  const visited = new Set<string>();
  const branch = (root: ProjectCard): ProjectCard[] => {
    const result: ProjectCard[] = [];
    const visit = (project: ProjectCard) => {
      if (visited.has(project.slug)) return;
      visited.add(project.slug); result.push(project);
      for (const child of children.get(project.slug) ?? []) visit(child);
    };
    visit(root); return result;
  };
  const groups = roots.map((root) => ({ key: root.slug, label: root.title, projects: branch(root) }));
  for (const project of cards.sort((a, b) => a.slug.localeCompare(b.slug))) {
    if (!visited.has(project.slug)) groups.push({ key: project.slug, label: project.title, projects: branch(project) });
  }
  return groups;
}

function toProjectCard(
  rec: ProjectRecord,
  reads: AuthorityReadSet,
): ProjectCard {
  const counts: Pick<ProjectCard, "running" | "blocked" | "ready"> = {
    running: null, blocked: null, ready: null,
  };

  return {
    slug: rec.slug,
    title: rec.title || rec.slug,
    status: rec.status ?? "active",
    parent: rec.parent,
    types: [...(rec.types ?? [])].sort(),
    tags: [...(rec.tags ?? [])].sort(),
    // the declaration layer's routing surface, the most important line on a
    // project card
    description: rec.description,
    exposure: rec.exposure,
    attention: undefined,
    ...counts,
    // instances belong to the project; an unwired source is undefined, left
    // empty rather than guessed or faked
    instances: rec.instances?.map((i) => ({
      kind: (["cron", "workflow", "hand", "card"].includes(i.kind) ? i.kind : "card") as ProjectInstance["kind"],
      name: i.name,
      state: (["running", "blocked", "ready", "dead"].includes(i.state) ? i.state : "ready") as ProjectInstance["state"],
      detail: i.detail,
      ref: typeof i.ref === "string" ? i.ref : undefined,
    })) as ProjectInstance[] | undefined,
    // The intent graph index (ADR 0109).
    //
    // Three distinct upstream states collapse to exactly two rendered ones,
    // and the collapse is deliberate: the whole source being unreachable and
    // this one project's graph failing to read are both "can't know" (null),
    // while an entry that is actually present is the only thing allowed to
    // mean "confirmed". Never let a missing key become an empty graph — that
    // would render an unbound store as "this project has no intent", the same
    // lie as reporting an unwired board as zero cards.
    project_intent: reads.project_intents == null
      ? null
      : reads.project_intents[rec.slug] ?? null,
  } as unknown as ProjectCard;
}

// ── The team domain ────────────────────────────────────────────────────

export function buildTeam(reads: AuthorityReadSet): TeamSummary {
  const roster = reads.team?.roster ?? [];
  const counts = new Map<string, number>();

  for (const r of roster) {
    const division = typeof r.division === "string" ? r.division : null;
    if (division) counts.set(division, (counts.get(division) ?? 0) + 1);
  }

  const portal = buildTeamPortal(reads);
  if (!portal && reads.sources?.team?.ok) {
    throw new Error("Team 源自报 ok 但缺少 team.portal;拒绝降级为角色计数");
  }

  return {
    // when the portal is present it takes priority, since it carries division and the roster index may not
    roles: portal ? portal.stats.roles : roster.length,
    divisions: portal
      ? divisionCounts(portal.roster)
      : [...counts.entries()].sort((a, b) => b[1] - a[1]).map(([key, count]) => ({ key, label: key, count })),
    portal,
  } as TeamSummary;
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
function buildTeamPortal(reads: AuthorityReadSet): TeamPortal | undefined {
  const raw = reads.team?.portal;
  if (!raw) return undefined;

  const roster = (raw.roles ?? []).map((r) => {
    const groups = Object.entries(r.resources ?? {})
      .map(([kind, names]) => ({ kind, names: names ?? [] }))
      .filter((g) => g.names.length > 0)
      .sort((a, b) => b.names.length - a.names.length);

    return {
      name: r.name,
      ...(r.graph_version === undefined ? {} : { graph_version: r.graph_version }),
      division: r.division || "未分组",
      hand: r.hand || "未指定",
      project: r.project && r.project !== "*" ? r.project : undefined,
      is_orchestrator: r.is_orchestrator === true,
      does: r.does ?? "",
      resources: groups,
      resource_count: groups.reduce((n, g) => n + g.names.length, 0),
    };
  }) as TeamRole[];

  const resources = (raw.resources ?? []).map((x) => {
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
  }) as TeamResource[];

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
	    ops: raw.ops ? buildTeamOps(raw.ops) : undefined,
	    health: buildTeamHealth(raw),
	  } as TeamPortal;
	}

function buildTeamDrafts(raw: NonNullable<AuthorityReadSet["team"]["portal"]>): TeamResourceDraft[] {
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
  })) as TeamResourceDraft[];
}

function buildTeamOps(raw: NonNullable<NonNullable<AuthorityReadSet["team"]["portal"]>["ops"]>): NonNullable<TeamPortal["ops"]> {
  const string = (row: Record<string, unknown>, key: string, fallback = "") =>
    typeof row[key] === "string" ? row[key] as string : fallback;
  const number = (row: Record<string, unknown>, key: string, fallback = 0) =>
    typeof row[key] === "number" && Number.isFinite(row[key]) ? row[key] as number : fallback;
  const boolean = (row: Record<string, unknown>, key: string) => row[key] === true;
  return {
    providers: (raw.providers ?? []).map((row) => ({
      name: string(row, "name"), kind: string(row, "kind"), status: string(row, "status", "unknown"),
      capabilities: Array.isArray(row.capabilities) ? row.capabilities.map(String) : [],
      authority_ceiling: string(row, "authority_ceiling", "propose"),
      scheduler: string(row, "scheduler"), scheduler_available: boolean(row, "scheduler_available"),
      adopt_exposed: boolean(row, "adopt_exposed"),
    })),
    runs: (raw.runs ?? []).map((row) => ({
      run_id: string(row, "run_id"), provider: string(row, "provider"),
      operation: string(row, "operation"), skill: string(row, "skill"),
      taskset_id: typeof row.taskset_id === "string" ? row.taskset_id : null,
      routine_id: typeof row.routine_id === "string" ? row.routine_id : null,
      status: string(row, "status", "unknown"), accepted: boolean(row, "accepted"),
      gate_action: typeof row.gate_action === "string" ? row.gate_action : null,
      baseline: typeof row.baseline === "number" ? row.baseline : null,
      candidate: typeof row.candidate === "number" ? row.candidate : null,
      n_tasks: typeof row.n_tasks === "number" ? row.n_tasks : null,
      n_sessions: typeof row.n_sessions === "number" ? row.n_sessions : null,
      started_at: typeof row.started_at === "string" ? row.started_at : null,
      ended_at: typeof row.ended_at === "string" ? row.ended_at : null,
      requested_by: typeof row.requested_by === "string" ? row.requested_by : null,
      has_proposal: boolean(row, "has_proposal"),
      draft_id: typeof row.draft_id === "string" ? row.draft_id : null,
    })),
    routines: (raw.routines ?? []).map((row) => {
      const schedule = row.schedule != null && typeof row.schedule === "object" && !Array.isArray(row.schedule)
        ? row.schedule as Record<string, unknown> : {};
      return {
        routine_id: string(row, "routine_id"), name: string(row, "name"),
        operation: string(row, "operation"), provider: string(row, "provider"),
        skill: string(row, "skill"), taskset_id: string(row, "taskset_id"),
        backend: string(row, "backend", "mock"), model: string(row, "model"),
        max_tasks: number(row, "max_tasks", 40), edit_budget: number(row, "edit_budget", 4),
        schedule: { kind: "daily" as const, hour: number(schedule, "hour", 3), minute: number(schedule, "minute", 17) },
        authority_ceiling: string(row, "authority_ceiling", "propose"),
        status: string(row, "status", "unknown"),
        created_by: string(row, "created_by") || undefined,
        created_at: string(row, "created_at") || undefined,
      };
    }) as NonNullable<TeamPortal["ops"]>["routines"],
    tasksets: (raw.tasksets ?? []).map((row) => ({
      taskset_id: string(row, "taskset_id"), skill: string(row, "skill"),
      reviewed: boolean(row, "reviewed"), reviewed_by: string(row, "reviewed_by") || undefined,
      reviewed_at: string(row, "reviewed_at") || undefined, note: string(row, "note") || undefined,
      n_sessions: number(row, "n_sessions"), task_count: number(row, "task_count"),
    })) as NonNullable<TeamPortal["ops"]>["tasksets"],
    stats: {
      candidates: raw.stats?.candidates ?? 0,
      active_routines: raw.stats?.active_routines ?? 0,
      reviewed_tasksets: raw.stats?.reviewed_tasksets ?? 0,
    },
  };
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
function buildTeamHealth(raw: NonNullable<AuthorityReadSet["team"]["portal"]>): TeamHealthItem[] {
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

export function buildInfra(reads: AuthorityReadSet): InfraGroup[] {
  const buckets = reads.infra?.buckets ?? {};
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
  } as InfraCapability;
}
