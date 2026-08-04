import type { CockpitSnapshot, MessageItem, ProjectCard, Ref } from "../../contract/cockpit.js";
import type { RecordProjection } from "../../contract/receipt.js";
import type { WorkItemProjection } from "../../contract/work-item.js";
import { sanitizeBoardGraphs, sanitizeBoards, sanitizeCronJobs } from "./board.js";
import { SLUG_RE } from "../../contract/intent.js";
import {
  credentialsOk,
  issueClaims,
  issueSession,
  loginEnabled,
  sessionClaims,
  sessionUser,
  type LoginConfig,
} from "./session.js";

export type Principal =
  | { kind: "founder"; id: string }
  | { kind: "partner"; id: string; projects: string[] };

/**
 * 私域用户表里的一条账号(实施计划 W0)。panel 经 `user_authenticate` 拿到它。
 *
 * `role` → `Principal.kind` 的映射是 1:1 的(owner→founder / member→partner),
 * 故这里**不新增第三套词汇**。ADR 会在 W5 把 `founder|partner` 整体改名成 `owner|member`,
 * 那是一次纯改名;现在改会和 `scopeCockpit` 的重写撞在一起。
 */
export interface BrainUser {
  id: string;
  role: "owner" | "member";
  session_epoch: number;
}

export function roleToKind(role: BrainUser["role"]): Principal["kind"] {
  return role === "owner" ? "founder" : "partner";
}

export function kindToRole(kind: Principal["kind"]): BrainUser["role"] {
  return kind === "founder" ? "owner" : "member";
}

/** 用户表里的账号 + 它被授权的项目 → Principal。 */
export function principalOf(user: BrainUser, projects: string[]): Principal {
  return user.role === "owner"
    ? { kind: "founder", id: user.id }
    : { kind: "partner", id: user.id, projects };
}

/** 签发一个由私域用户表背书的会话(与 env 那条腿并列,见 `authenticatePrincipal`)。 */
export function issueBrainSession(user: BrainUser, cfg: LoginConfig): string {
  return issueClaims({ user: user.id, role: user.role, epoch: user.session_epoch }, cfg);
}

/**
 * 从会话 cookie 还原一个由私域用户表背书的 Principal。
 *
 * ★ **不做 epoch 校验** —— 那需要问大脑(当前 epoch 是多少),是一次 I/O。
 *   校验放在调用方(`server.ts`),它有缓存也有 async。这里保持纯函数,便于冒烟。
 */
export function brainPrincipalFromSession(
  token: string | null,
  cfg: LoginConfig,
  projectsOf: (id: string) => string[],
): { principal: Principal; epoch: number } | null {
  const claims = sessionClaims(token, cfg);
  if (!claims) return null;
  const user: BrainUser = { id: claims.user, role: claims.role, session_epoch: claims.epoch };
  return { principal: principalOf(user, projectsOf(claims.user)), epoch: claims.epoch };
}

export interface PartnerLogin {
  id: string;
  password: string;
  projects: string[];
}

export interface PrincipalLogin {
  principal: Principal;
  session: LoginConfig;
}

const PRINCIPAL_ID = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;

export function parsePartnerLogins(raw: string, founderId = ""): PartnerLogin[] {
  if (!raw.trim()) return [];
  let value: unknown;
  try {
    value = JSON.parse(raw);
  } catch {
    throw new Error("OC_PARTNER_USERS 必须是 JSON 数组");
  }
  if (!Array.isArray(value) || value.length > 20) throw new Error("OC_PARTNER_USERS 须是最多 20 个账号的数组");
  const seen = new Set<string>();
  return value.map((item, index) => {
    if (item == null || typeof item !== "object" || Array.isArray(item)) {
      throw new Error(`OC_PARTNER_USERS[${index}] 必须是对象`);
    }
    const source = item as Record<string, unknown>;
    const extra = Object.keys(source).filter((key) => !["id", "password", "projects"].includes(key));
    const id = String(source.id ?? "");
    const password = String(source.password ?? "");
    if (extra.length) throw new Error(`partner ${id || index} 多余字段:${extra.join(",")}`);
    if (!PRINCIPAL_ID.test(id) || id === founderId || seen.has(id)) throw new Error(`partner id 非法或重复:${id}`);
    if (!password) throw new Error(`partner ${id} 缺 password`);
    if (!Array.isArray(source.projects) || source.projects.length === 0 || source.projects.length > 50) {
      throw new Error(`partner ${id} projects 须为 1–50 个 slug`);
    }
    const projects = [...new Set(source.projects.map(String))];
    if (projects.some((project) => !SLUG_RE.test(project))) throw new Error(`partner ${id} 含非法 project slug`);
    seen.add(id);
    return { id, password, projects };
  });
}

function partnerSession(base: LoginConfig, partner: PartnerLogin): LoginConfig {
  return {
    ...base,
    user: partner.id,
    password: partner.password,
    secret: `${base.secret || `${base.user}\n${base.password}`}\n${partner.id}\n${partner.password}`,
    bypass: false,
  };
}

export function principalLoginEnabled(base: LoginConfig, partners: PartnerLogin[]): boolean {
  return !base.bypass && (loginEnabled(base) || partners.length > 0);
}

export function authenticatePrincipal(
  user: string,
  password: string,
  base: LoginConfig,
  partners: PartnerLogin[],
): PrincipalLogin | null {
  if (!principalLoginEnabled(base, partners)) return null;
  const candidates: PrincipalLogin[] = [
    ...(loginEnabled(base) ? [{ principal: { kind: "founder" as const, id: base.user }, session: base }] : []),
    ...partners.map((partner) => ({
      principal: { kind: "partner" as const, id: partner.id, projects: partner.projects },
      session: partnerSession(base, partner),
    })),
  ];
  let match: PrincipalLogin | null = null;
  for (const candidate of candidates) {
    if (credentialsOk(user, password, candidate.session)) match = candidate;
  }
  return match;
}

export function principalFromSession(
  token: string | null,
  base: LoginConfig,
  partners: PartnerLogin[],
): Principal | null {
  if (!principalLoginEnabled(base, partners)) return null;
  if (loginEnabled(base) && sessionUser(token, base) === base.user) return { kind: "founder", id: base.user };
  for (const partner of partners) {
    if (sessionUser(token, partnerSession(base, partner)) === partner.id) {
      return { kind: "partner", id: partner.id, projects: partner.projects };
    }
  }
  return null;
}

export function issuePrincipalSession(login: PrincipalLogin): string {
  return issueSession(login.session);
}

const PARTNER_REF_SCHEMES = new Set(["project", "kanban", "records"]);

function refProject(ref: Ref): { project?: string; board?: string } {
  const project = /^project:\/\/([a-z0-9][a-z0-9-]{0,63})$/.exec(ref.href)?.[1];
  const board = /^kanban:\/\/([a-z0-9][a-z0-9-]{0,63})\//.exec(ref.href)?.[1];
  return { project, board };
}

function refAllowed(ref: Ref, projects: Set<string>, boards: Set<string>): boolean {
  const { project, board } = refProject(ref);
  if (project) return projects.has(project);
  if (board) return boards.has(board);
  return ref.href.startsWith("records://") && PARTNER_REF_SCHEMES.has("records");
}

function sanitizeProject(project: ProjectCard): ProjectCard {
  const {
    attention: _attention,
    instances: _instances,
    memory_ref: _memory,
    area: _area,
    goals: _goals,
    division: _division,
    ...safe
  } = project;
  return safe;
}

function sanitizeMessage(
  message: MessageItem,
  projects: Set<string>,
  boards: Set<string>,
): MessageItem | null {
  const originAllowed = message.origin == null
    || (message.origin.kind === "project" && projects.has(message.origin.slug));
  const evidenceAllowed = refAllowed(message.evidence_ref, projects, boards);
  if (!originAllowed || !evidenceAllowed) return null;
  return {
    ...message,
    action_ref: message.action_ref && refAllowed(message.action_ref, projects, boards)
      ? message.action_ref
      : undefined,
    guide: undefined,
    actions: undefined,
  };
}

function sanitizeRecord(
  record: RecordProjection,
  projects: Set<string>,
  boards: Set<string>,
): RecordProjection | null {
  const refs = [...record.targets, ...record.evidence];
  if (!refs.some((ref) => {
    const { project, board } = refProject(ref);
    return (project != null && projects.has(project)) || (board != null && boards.has(board));
  })) return null;
  return {
    ...record,
    targets: record.targets.filter((ref) => refAllowed(ref, projects, boards)),
    evidence: record.evidence.filter((ref) => refAllowed(ref, projects, boards)),
    memory: undefined,
  };
}

function sanitizeWorkItem(item: WorkItemProjection, projects: Set<string>): WorkItemProjection | null {
  const project = /^project:\/\/([a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?)$/.exec(item.project.href)?.[1];
  if (project == null || !projects.has(project)) return null;
  return {
    ...item,
    goals: null,
    labels: undefined,
    constraints: null,
    exceptions: [],
    context: null,
    context_revision: null,
    artifact_index: null,
    coordinator_role: null,
    required_roles: null,
    allowed_roles: null,
    preferred_hands: null,
    allowed_hands: null,
    workflow: null,
    // ★ `board` 刻意**不置空**(与 root_card 相反):它只是这个 partner 本来就
    //   看得见的那个活的板名,不泄漏任何多余东西;而可见板集合要靠它重建 ——
    //   置空的话 partner 的看板会被整个滤成"确认为空"。
    root_card: null,
    execution_surface: null,
    // ★ `created_by` 刻意**保留**(2026-08-04,实施计划 W5)。
    //
    // 此前置 null。但创始人定的协作语义是「项目可共享,执行严格归个人 ——
    // 别人只能看不能领」,而"只能看"要成立,得先看得出**这是谁的活**。
    // 没有归属标记的共享列表比不共享更糟:你分不清哪些该动、哪些不该动。
    //
    // 泄漏面:它只暴露一个 user id,而能看到这条活的人本来就与它同项目。
    // 「不能领」由另一处结构性保证 —— member 的所有 POST 在 server.ts 就 403,
    // 动作**根本不下发**(与 ADR 0082「危险动作因不在闭集里而结构性不可表达」同款)。
    created_by: item.created_by,
    current_roles: null,
    current_hands: null,
  };
}

/**
 * WorkItem 的归属 —— 从 `created_by_ref` 取(它已在 egress 白名单里出境)。
 *
 * ★ 刻意**不新增** `owner` 字段:归属信息本来就随资源过来了,再加一个就是第二真相源。
 * 取不出 → `null` = **无主**,消费端当"谁都不能操作"处理,**不猜**。
 */
export function workItemOwner(item: { created_by?: string | null }): string | null {
  const ref = String(item.created_by ?? "");
  for (const scheme of ["principal://", "agent://"]) {
    if (ref.startsWith(scheme)) return ref.slice(scheme.length) || null;
  }
  return null;
}

/** 这条资源归不归 `principal`。无主 → 对谁都是 false。 */
export function ownedBy(owner: string | null, principal: Principal): boolean {
  return owner !== null && owner === principal.id;
}

/**
 * 把一份读模型编译成某个 principal 该看到的样子(实施计划 W5)。
 *
 * ## 逐字段的规则来自 `contract/scoping.ts`,不来自这里
 *
 * 那张表是 `Record<keyof CockpitSnapshot, …>` —— **快照加字段而不定规则会编译失败**。
 * 这一点是刻意的:这套改造最容易出的错不是某处写错,而是**漏掉一个标签页**,
 * 而漏掉的表现是「B 在某个页面看到了 A 的东西」,不报错。
 * 与其靠记忆穷举所有频道,不如让类型系统去记。
 *
 * ## 三条不变式
 *
 * 1. `shared`(team / infra)对**所有已认证用户**原样放行 —— 这就是创始人定的
 *    「除了 team infra 之外都按用户切」里的那个例外。
 * 2. `per-user` 的过滤**主要在私域完成**(W2/W3);这里是**纵深**,不是唯一防线。
 * 3. `derived`(projects / areas / goals)按可见项目收窄。
 */
export function scopeCockpit(snapshot: CockpitSnapshot, principal: Principal): CockpitSnapshot {
  if (principal.kind === "founder") return snapshot;

  const configured = new Set(principal.projects);
  const sharedProjects = snapshot.projects.flatMap((group) => group.projects)
    .filter((project) => configured.has(project.slug) && project.exposure === "public")
    .map(sanitizeProject);
  const groups = sharedProjects.length > 0
    ? [{ key: "shared", label: "共享项目", projects: sharedProjects }]
    : [];
  const projects = new Set(groups.flatMap((group) => group.projects.map((project) => project.slug)));
  const labels = groups.flatMap((group) => group.projects.map((project) => project.title));

  /*
   * 可见 WorkItem 要先算出来 —— 可见板集合依赖它(ADR 0087 修订)。
   *
   * 板粒度从「一个项目一块」变成「一个 WorkItem 一块」之后,原来的
   * `project.board ?? project.slug` 只会命中**项目板**,partner 的活各自在
   * `wi_*` 板上,于是 `sanitizeBoards`/`sanitizeBoardGraphs` 会把一切滤空 ——
   * 而它们返回的是 `[]`(权威确认为空)而不是 `null`(不可用),
   * partner 看到的会是「确认没有卡」这句**假话**。
   */
  const visibleWorkItems = snapshot.workitems
    ?.map((item) => sanitizeWorkItem(item, projects))
    .filter((item): item is WorkItemProjection => item !== null) ?? snapshot.workitems;

  const boards = new Set([
    // ① 项目板:存量 WorkItem 的卡 + 不属于任何活的临时卡都在这儿(混合模式永久存在)
    ...groups.flatMap((group) => group.projects.map((project) => project.board ?? project.slug)),
    // ② 这个 partner 看得见的每个活自己的板
    ...(visibleWorkItems ?? []).map((item) => item.board).filter((b): b is string => b != null),
  ]);

  return {
    ...snapshot,
    sources: Object.fromEntries(Object.entries(snapshot.sources)
      .filter(([name]) => ["kanban", "boards", "runs", "workitems", "records", "projects", "board_graphs"].includes(name))),
    focus: {
      mainline: labels.length === 1 ? labels[0] : labels.length > 1 ? `共享项目 ${labels.length} 个` : "没有已授权项目",
      weekly: [],
      notdoing: [],
    },
    messages: snapshot.messages
      .map((message) => sanitizeMessage(message, projects, boards))
      .filter((message): message is MessageItem => message !== null),
    runs: snapshot.runs?.filter((run) => run.source.board != null && boards.has(run.source.board)) ?? snapshot.runs,
    board_graphs: sanitizeBoardGraphs(snapshot.board_graphs, boards),
    boards_detail: sanitizeBoards(snapshot.boards_detail, boards),
    cron: sanitizeCronJobs(),
    workitems: visibleWorkItems,
    records: snapshot.records?.map((record) => sanitizeRecord(record, projects, boards))
      .filter((record): record is RecordProjection => record !== null) ?? snapshot.records,
    areas: [],
    goals: [],
    projects: groups,
    // ★ team / infra 在 `contract/scoping.ts` 里是 `shared` 档 —— 但那说的是
    //   **不按用户分区**(它们没有 owner,不需要加用户维度),**不是**"人人可见"。
    //
    //   分区与可见性是两根**正交**的轴,别混:
    //     · 分区(本轮的题):这份数据要不要按 user 切成 N 份?team/infra → 不要。
    //     · 可见性(既有的题):某个 principal 该不该看到它?partner → 不该(既有裁决)。
    //
    //   所以这里**保持清空**。曾经想当然地改成 `snapshot.team` 放行,那是把
    //   「不分区」误读成「不设防」,等于静默放宽一条 smoke 里有断言守着的边界。
    team: { roles: 0, divisions: [] },
    infra: [],
    intents: [],
  };
}