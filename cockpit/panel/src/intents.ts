import { randomUUID } from "node:crypto";
import {
  INTENT_OPS,
  INTENT_READONLY_FIELDS,
  INTENT_TARGETS,
  MAX_CONTENT,
  SLUG_RE,
  type Intent,
  type IntentOp,
  type IntentTarget,
} from "../../contract/intent.js";

/**
 * 意图受理 —— 公网侧的**第一道**闸(ADR 0063 裁决 D/E)。
 *
 * 摆正定位:**私域 `dumper/intents.py` 那道白名单才是权威**,这里这道只是早失败,
 * 目的是别把明显非法的东西推上 bus 占位置。任何"公网校过了就该放行"的想法都是错的
 * —— 公网写的是提案,不是真相。
 *
 * 因此本文件**不许有私域没有的允许集**:允许集全部来自 `contract/intent.ts`(私域的 TS 镜像)。
 * 两侧规则一旦分叉,就会出现"公网自测全通、私域一条也应用不了"的假象 —— 已实测踩过。
 *
 * 五个 target 的语义(见 `dumper/apply.py`,经 ADR 0071 扩面 · 0073 加 goal · 0076 加 area):
 * · memory  → 经 `memory_tools.write()`,即手回流学习的同一条既有路径(ADR 0021 / learn_deposit)。
 *   **必须带 slug**,且 slug 要是已存在的项目 —— 那是**顺序要求**(先有项目再写记忆,
 *   同私域先 oc-init 再写 memory),不再是"公网不许建项目"的功能限制(ADR 0071)。
 * · project → 写声明层 `project/core/<slug>.yaml`(ADR 0069),content = description。
 *   exposure **写不了**:它是数据 scope 的单向门,只能创始人在私域改。
 * · team    → **直接改** `team/core/{resources,roster}.yaml`(ADR 0071 推翻了 0064 的"只收推荐")。
 *   scope 区分两个声明源;安全靠私域的 validate_roster —— 红则整文件回滚。
 * · goal    → 写 `goal/core/goals.yaml`(ADR 0073),content = why。
 *   **status 写不了**;`budget` 已不再是 goal 的字段(0076 搬到 area)。
 * · area    → 写 `goal/core/areas.yaml`(ADR 0076),content = why(**永久理由**)。
 *   **budget / status 写不了**:它们是 project-learner 被考核的分母,
 *   指标不能被被测者修改(Goodhart)。新建领域一律落 budget=0 / status=paused 的空壳。
 */

export interface IntentRequest {
  target?: unknown;
  op?: unknown;
  slug?: unknown;
  title?: unknown;
  content?: unknown;
  scope?: unknown;
  category?: unknown;
  division?: unknown;
  /** project / goal 共用:归属领域(单值,ADR 0076) */
  area?: unknown;
  /** goal 专用 */
  horizon?: unknown;
  /** goal 专用 */
  success?: unknown;
  /** area 专用:什么算健康(领域无 success,只有维护标准) */
  standard?: unknown;
  /** area 专用:该域的一等对象名词 */
  objects?: unknown;
  /** project 专用:服务哪些目标(多对多) */
  goals?: unknown;
  /** ★ 下面三个是**控制器**,收到即 400(见 INTENT_READONLY_FIELDS)—— 声明它们只是为了能检测到。 */
  exposure?: unknown;
  budget?: unknown;
  status?: unknown;
}

export type IntentCheck = { ok: true; intent: Intent } | { ok: false; reason: string };

export function accept(req: IntentRequest): IntentCheck {
  const target = String(req.target ?? "");
  if (!(INTENT_TARGETS as readonly string[]).includes(target)) {
    return {
      ok: false,
      reason: `target 只允许 ${INTENT_TARGETS.join(" | ")}(裁决 E),收到:${target || "空"}`,
    };
  }

  // 私域 OPS 目前只有 upsert;缺省填它,显式传别的一律拒(允许集不是拒绝集)
  const op = String(req.op ?? "upsert");
  if (!(INTENT_OPS as readonly string[]).includes(op)) {
    return { ok: false, reason: `op 只允许 ${INTENT_OPS.join(" | ")},收到:${op}` };
  }

  const content = typeof req.content === "string" ? req.content : "";
  if (!content.trim()) return { ok: false, reason: "upsert 缺 content" };
  if (content.length > MAX_CONTENT) return { ok: false, reason: `content 超长(>${MAX_CONTENT})` };

  // scope 语义随 target 变(与私域 intents.py 逐字对齐):
  //   memory → 只允许 project · team → 必须 resource|role · project → 不看 scope
  const scope = String(req.scope ?? "project");
  if (target === "memory" && scope !== "project") {
    return { ok: false, reason: `scope 越界:${scope}(公网回流只允许 project)` };
  }
  if (target === "team" && scope !== "resource" && scope !== "role") {
    return { ok: false, reason: `team 意图的 scope 须是 resource | role,收到:${scope}` };
  }

  const slug = req.slug == null ? null : String(req.slug);
  if (slug !== null && !SLUG_RE.test(slug)) {
    return { ok: false, reason: `slug 非法:${slug.slice(0, 80)}(须匹配 ${SLUG_RE.source})` };
  }
  // 早失败,别浪费一次跨域往返 —— 三者缺 slug 私域一定拒
  if (target === "memory" && !slug) {
    return { ok: false, reason: "memory 写入需要 slug(项目维度记忆,scope=project)" };
  }
  if (target === "project" && !slug) {
    return { ok: false, reason: "project 意图缺 slug(项目标识 = 看板名 = 记忆 namespace)" };
  }
  if (target === "team" && !slug) {
    return { ok: false, reason: "team 意图缺 slug(= 条目 name)" };
  }
  if (target === "goal" && !slug) {
    return { ok: false, reason: "goal 意图缺 slug(目标标识 = project 侧 goals[] 的引用值)" };
  }
  if (target === "area" && !slug) {
    return { ok: false, reason: "area 意图缺 slug(领域标识 = goals/projects 侧 area 的引用值)" };
  }

  // ★ 控制器字段**显式拒绝**,不静默丢弃 —— 静默会让用户以为改成功了。
  //   与私域"不 pick 就不存在"的构造式白名单不同,是刻意的:公网这层要给人看得见的反馈。
  //     exposure        —— 单向门,已出境收不回(ADR 0071 §4)
  //     budget / status —— project-learner 被考核的分母,指标不能被被测者修改
  //                        (ADR 0073 裁决 D → 0076 搬到 area 身上,禁制不变)
  const forbidden = INTENT_READONLY_FIELDS.filter((f) => req[f as keyof IntentRequest] != null);
  if (forbidden.length) {
    return {
      ok: false,
      reason: `字段不可写:${forbidden.join(" / ")} —— 它们是控制器不是数据,只能创始人在私域改`,
    };
  }

  // 归属领域(ADR 0076)。新建必填由**私域**判(闭集在 areas.yaml),这里只做形校验。
  const area = req.area == null ? null : String(req.area);
  if (area !== null && !SLUG_RE.test(area)) {
    return { ok: false, reason: `area 非法:${area.slice(0, 40)}(须匹配 ${SLUG_RE.source})` };
  }

  // area 的一等对象(ADR 0076 裁决 C):大写开头的英文名词,与私域同一条正则。
  let objects: string[] | null = null;
  if (req.objects != null) {
    if (!Array.isArray(req.objects)) return { ok: false, reason: "objects 必须是数组" };
    for (const o of req.objects) {
      if (typeof o !== "string" || !/^[A-Z][A-Za-z]{1,30}$/.test(o)) {
        return {
          ok: false,
          reason: `objects 含非法名:${String(o).slice(0, 40)}(须大写开头的英文名词,如 Opportunity)`,
        };
      }
    }
    objects = req.objects as string[];
  }

  // project 的 goals(多对多,ADR 0073)。新建项目必填由**私域**判(闭集在那边),
  // 这里只做形校验 —— 公网拿不到 active 目标闭集,硬判会误伤。
  let goals: string[] | null = null;
  if (req.goals != null) {
    if (!Array.isArray(req.goals)) return { ok: false, reason: "goals 必须是数组" };
    for (const g of req.goals) {
      if (typeof g !== "string" || !SLUG_RE.test(g)) {
        return { ok: false, reason: `goals 含非法 slug:${String(g).slice(0, 40)}` };
      }
    }
    goals = req.goals as string[];
  }
  return {
    ok: true,
    intent: {
      id: `it-${new Date().toISOString().slice(0, 10).replace(/-/g, "")}-${randomUUID().slice(0, 8)}`,
      target: target as IntentTarget,
      op: op as IntentOp,
      title: req.title == null ? null : String(req.title).slice(0, 200),
      scope: scope as Intent["scope"],
      slug,
      category: req.category == null ? null : String(req.category).slice(0, 40),
      division: req.division == null ? null : String(req.division).slice(0, 40),
      area,
      content,
      ...(target === "goal" && req.horizon != null
        ? { horizon: String(req.horizon).slice(0, 12) }
        : {}),
      ...(target === "goal" && Array.isArray(req.success)
        ? { success: (req.success as unknown[]).map((s) => String(s).slice(0, 200)).slice(0, 10) }
        : {}),
      ...(target === "area" && req.standard != null
        ? { standard: String(req.standard).slice(0, 300) }
        : {}),
      ...(target === "area" && objects ? { objects: objects.slice(0, 12) } : {}),
      ...(goals ? { goals } : {}),
      submitted_at: new Date().toISOString(),
    },
  };
}
