import type { CockpitSnapshot } from "../../contract/cockpit.js";
import { enumerablePageFilters, PAGE_FILTERS } from "../../contract/page-filters.js";
import type { UiActionCall } from "../../contract/ui-action.js";
import { DOMAINS, EDGE, FLOW, GUIDES, type NavKey } from "./nav";

/**
 * 导航目的地索引 —— **座舱唯一不可替代的那件事**。
 *
 * ## 为什么这个文件存在
 *
 * 能力早就有(`ui.navigate` / `ui.select-object` / `ui.apply-filter` / `ui.reveal-evidence`
 * 能到达快照里的每一个对象),缺的是**入口接反了**:
 *
 * | | 索引大小 | 交互 |
 * |---|---|---|
 * | ⌘P palette(旧) | 11 条静态左栏标签 | ✅ 即时、确定、不花钱 |
 * | `ui.*`(经模型) | 几百个目的地 | ❌ 一次模型往返 + 一次「帮我操作」点击 |
 *
 * 于是产品里**最高频**的意图(「带我去 X」)走了**最长**的路。本文件把大索引接到快索引的
 * 入口上:⌘P 直接喂 `executeUiAction`,零模型、零配额、零 429。
 *
 * ## 一个索引,一个执行器,三个入口
 *
 * 目的地在这里枚举一次;执行永远走 `actions/registry.ts::executeUiAction`(它自带
 * 闭集校验 + 执行后重读 URL 验证)。三个入口 —— 敲 ⌘P / 说给助手 / 点引用 —— 共用这一套。
 * **不给导航造第二条路**:两条路迟早对同一个 ref 给出不同结果,而那是最难查的一类不信任感。
 *
 * ## partner
 *
 * 收窄与 `executeUiAction` 内部完全一致(频道限 `PARTNER_VIEWS`、对象限 `project`)。
 * 这里少给一条也不算安全 —— 真闸在执行器里;这里过滤只是**不把够不到的东西摆出来**。
 */

export interface Destination {
  /** 稳定 key,给 React list 用。 */
  id: string;
  /** 主标题 —— 用户会读的那行。 */
  label: string;
  /** 右侧灰字:这是什么类别 / 到了会看到什么。 */
  hint: string;
  /**
   * 选中后交给 `executeUiAction` 的调用**序列**(按序执行,前一步失败即停)。
   *
   * 为什么是序列不是单个:`ui.apply-filter` 在执行器里**要求你已经在那个页面上**
   * (它是「改当前视图的筛选」,不是「跳过去再筛」)。而从 ⌘P 说「去 team 的 health 视角」
   * 是从任意页面发起的 —— 所以筛选类目的地天然是 navigate + apply-filter 两步。
   * 拆成序列而不是给执行器加一个「顺便跳过去」的旁路:执行器的每条动作各守各的语义,
   * 组合发生在**调用方**,不在闸里面。
   */
  calls: UiActionCall[];
  /** 排序用:越小越靠前。频道 < 对象 < 筛选 < 证据。 */
  rank: number;
}

const KIND_LABEL: Record<string, string> = {
  area: "领域",
  goal: "目标",
  project: "项目",
  role: "角色",
  "team-resource": "团队资源",
  infra: "基础设施",
};

/** 快照里全部可选中对象 —— 与 `actions/registry.ts::exists()` 覆盖同一批,别只列一半。 */
function objectDestinations(snapshot: CockpitSnapshot, partner: boolean): Destination[] {
  const out: Destination[] = [];
  const push = (kind: string, id: string, label: string): void => {
    const ref = `${kind}:${id}`;
    out.push({
      id: `obj:${ref}`,
      label,
      hint: KIND_LABEL[kind] ?? kind,
      calls: [{ id: "ui.select-object", params: { object_ref: ref } }],
      rank: 2,
    });
  };

  for (const group of snapshot.projects) {
    for (const project of group.projects) push("project", project.slug, project.title || project.slug);
  }
  // partner 只能选中 project(与执行器里的收窄一致),其余不摆出来
  if (partner) return out;

  for (const area of snapshot.areas) push("area", area.slug, area.title || area.slug);
  for (const goal of snapshot.goals) push("goal", goal.slug, goal.title || goal.slug);
  for (const role of snapshot.team.portal?.roster ?? []) push("role", role.name, role.name);
  for (const resource of snapshot.team.portal?.resources ?? []) push("team-resource", resource.name, resource.name);
  for (const group of snapshot.infra) {
    for (const item of group.items) push("infra", item.name, item.title || item.name);
  }
  return out;
}

/** 枚举型筛选的全部 (view,key,value) —— 由 `contract/page-filters.ts` 单源吐出。 */
function filterDestinations(partner: boolean): Destination[] {
  if (partner) return [];
  return enumerablePageFilters().map(({ view, key, value, what }) => ({
    id: `filter:${view}.${key}=${value}`,
    label: `${view} · ${key}=${value}`,
    hint: what,
    calls: [
      // 先到那一页,再落筛选 —— 见 `Destination.calls` 的注释。
      { id: "ui.navigate", params: { view: view as NavKey } },
      { id: "ui.apply-filter", params: { view, key, value } },
    ],
    rank: 3,
  }));
}

export function buildDestinations(snapshot: CockpitSnapshot, partner: boolean): Destination[] {
  const channels = partner
    ? [...EDGE, ...FLOW, ...DOMAINS.filter((d) => d.key === "projects")]
    : [...EDGE, ...FLOW, ...DOMAINS, ...GUIDES];

  const channelDests: Destination[] = channels.map((d) => ({
    id: `nav:${d.key}`,
    label: d.label,
    hint: "频道",
    calls: [{ id: "ui.navigate", params: { view: d.key as NavKey } }],
    rank: 1,
  }));

  return [
    ...channelDests,
    ...objectDestinations(snapshot, partner),
    ...filterDestinations(partner),
  ];
}

/**
 * 匹配 —— 刻意**只做子串**,不做模糊。
 *
 * 模糊匹配在几百个候选上会把不相关的东西排到前面,而导航的信任契约是
 * 「我打了什么就该出现什么」。宁可少召回,不可乱排序。
 */
export function matchDestinations(all: Destination[], query: string, limit = 40): Destination[] {
  const q = query.trim().toLowerCase();
  if (!q) return all.filter((d) => d.rank === 1);
  const hit = all.filter(
    (d) => d.label.toLowerCase().includes(q) || d.hint.toLowerCase().includes(q) || d.id.toLowerCase().includes(q),
  );
  return hit.sort((a, b) => a.rank - b.rank || a.label.localeCompare(b.label)).slice(0, limit);
}

/** 供自检:目的地总数与分类计数(e2e / smoke 断言用)。 */
export function destinationStats(all: Destination[]): Record<string, number> {
  return {
    total: all.length,
    channels: all.filter((d) => d.rank === 1).length,
    objects: all.filter((d) => d.rank === 2).length,
    filters: all.filter((d) => d.rank === 3).length,
    knownFilterViews: Object.keys(PAGE_FILTERS).length,
  };
}
