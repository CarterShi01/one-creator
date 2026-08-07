import type { CockpitSnapshot } from "../../contract/cockpit.js";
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
  /*
   * ADR 0091:**恒等。** 座舱侧不再按身份裁剪快照。
   *
   * ## 为什么这不是"放开数据"
   *
   * 裁剪本来就有两份实现,这里是**第二份**:
   *   · 第一份在私域 —— `app/snapshot.py` 收 `principal` 出快照,
   *     `app/http/cockpit_routes.py` 按 `(principal, board)` 分键缓存;
   *   · 第二份是这里 —— 旧注释自己就写着「**这里是纵深,不是唯一防线**」。
   *
   * 0091 用一条横切规则换掉 32 份面闭集,同一条纪律适用于这里:
   * **同一份真相不留第二份实现**。删掉的是纵深那一层,不是边界本身。
   *
   * ## 为什么保留函数与调用点,而不是删干净
   *
   * 调用点拿到的 `scoped` 还在做 `boardCardVisible` / `cronJobVisible` 这类
   * 「这张卡在不在你的快照里」的判断 —— 那些判断**仍然有效**(快照已按 principal 出),
   * 只是不再需要先裁一遍。保留恒等函数让这次改动只有一处语义变化,可读也可 revert。
   *
   * ⚠️ 随之成为死代码的 `sanitizeProject` / `sanitizeWorkItem` 等**本轮不删** ——
   * 面的塌缩与清单的清理分两步,同 `kernel/boundary/persona.py` 的处置。
   */
  void principal;
  return snapshot;
}
