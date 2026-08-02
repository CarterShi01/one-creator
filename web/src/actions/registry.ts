import { parseUiActionCall, type UiActionCall, type UiActionResult } from "../../../contract/ui-action";
import { NAV_KEYS, type NavKey } from "../nav";
import {
  domainForResourceObject,
  formatResourceObjectRef,
  parseResourceObjectRef,
  type ResourceObjectRef,
} from "../resource-object";
import type { CockpitSnapshot } from "../types";
import { copyText, isNavigable } from "../refs";
import { navigateToView, navigateWithParams, patchCurrentParams } from "../url";

export interface UiActionEnvironment {
  snapshot: CockpitSnapshot;
  partner: boolean;
}

const PARTNER_VIEWS = new Set<NavKey>(["home", "runs", "workitem", "map", "projects"]);
const FILTERS: Record<string, Record<string, RegExp>> = {
  home: {
    act: /^(all|decide|know|noise)$/,
    f: /^(all|decision|digest|workflow|infra|cost)$/,
    mode: /^(list|queue)$/,
  },
  runs: {
    st: /^(blocked|working|queued|done|ended|unknown)$/,
    hold: /^(human|system)$/,
    // 分辨率切换:WorkItem 列表(业务层) ↔ Card 看板(执行层)。同一批活的两个分辨率,
    // 不是两个页面 —— 看板刻意留在 Card 层,不上卷到 WorkItem(ADR 0083 §6)。
    bv: /^(list|board)$/,
    // 回执历史抽屉(原「记录」频道)+ 它的项目筛选。`~none` 是「无项目」桶的哨兵。
    hist: /^1$/,
    proj: /^(~none|[a-z0-9][a-z0-9-]{0,63})$/,
  },
  projects: {
    dim: /^(area|category|division|substrate|exposure)$/,
    group: /^[A-Za-z0-9\u3400-\u9fff][A-Za-z0-9._\-\u3400-\u9fff ]{0,79}$/,
    q: /^.{0,80}$/,
  },
  team: {
    lens: /^(roster|catalog|matrix|health)$/,
    division: /^[a-z0-9][a-z0-9._-]{0,63}$/,
    q: /^.{0,80}$/,
  },
  infra: {
    axis: /^(bucket|layer|gap)$/,
    bucket: /^[A-Za-z0-9\u3400-\u9fff][A-Za-z0-9._\-\u3400-\u9fff ]{0,79}$/,
    q: /^.{0,80}$/,
  },
  goals: { area: /^[a-z0-9][a-z0-9._-]{0,63}$/ },
};

function exists(snapshot: CockpitSnapshot, ref: ResourceObjectRef): boolean {
  if (ref.kind === "area") return snapshot.areas.some((item) => item.slug === ref.id);
  if (ref.kind === "goal") return snapshot.goals.some((item) => item.slug === ref.id);
  if (ref.kind === "project") {
    return snapshot.projects.some((group) => group.projects.some((item) => item.slug === ref.id));
  }
  if (ref.kind === "role") return snapshot.team.portal?.roster.some((item) => item.name === ref.id) === true;
  if (ref.kind === "team-resource") return snapshot.team.portal?.resources.some((item) => item.name === ref.id) === true;
  return snapshot.infra.some((group) => group.items.some((item) => item.name === ref.id));
}

function currentView(): NavKey {
  const value = new URLSearchParams(window.location.search).get("v") ?? "home";
  return (NAV_KEYS as readonly string[]).includes(value) ? value as NavKey : "home";
}

function currentSemanticView(): string {
  const params = new URLSearchParams(window.location.search);
  const view = currentView();
  return view === "map" ? params.get("kind") ?? "goals" : view;
}

function knownRefs(snapshot: CockpitSnapshot): Set<string> {
  const refs = new Set<string>();
  const add = (href?: string): void => { if (href) refs.add(href); };
  for (const message of snapshot.messages) {
    add(message.evidence_ref.href);
    add(message.action_ref?.href);
  }
  for (const group of snapshot.projects) for (const project of group.projects) add(project.memory_ref?.href);
  for (const item of snapshot.workitems ?? []) {
    add(item.project.href);
    add(item.context?.href);
    add(item.artifact_index?.href);
    add(item.root_card?.href);
  }
  for (const run of snapshot.runs ?? []) for (const evidence of run.evidence) add(evidence.href);
  for (const record of snapshot.records ?? []) {
    for (const target of record.targets) add(target.href);
    for (const evidence of record.evidence) add(evidence.href);
    add(record.memory?.href);
  }
  return refs;
}

function failure(action: UiActionCall, observation: string): UiActionResult {
  return { state: "failed", action_id: action.id, observation };
}

export async function executeUiAction(
  candidate: UiActionCall,
  environment: UiActionEnvironment,
): Promise<UiActionResult> {
  const action = parseUiActionCall(candidate);
  if (!action) return { state: "failed", action_id: "unknown", observation: "页面动作协议非法" };
  if (action.id === "ui.navigate") {
    const view = action.params.view;
    if (!(NAV_KEYS as readonly string[]).includes(view)) return failure(action, `未知工作面:${view}`);
    const nav = view as NavKey;
    if (environment.partner && !PARTNER_VIEWS.has(nav)) return failure(action, "当前身份无权打开该工作面");
    navigateToView(nav);
    await Promise.resolve();
    return currentView() === nav
      ? { state: "succeeded", action_id: action.id, observation: `已进入 ${nav}` }
      : failure(action, `地址栏未切换到 ${nav}`);
  }

  if (action.id === "ui.apply-filter") {
    const { view, key, value } = action.params;
    if (environment.partner && !PARTNER_VIEWS.has(view as NavKey)) return failure(action, "当前身份无权筛选该工作面");
    const rule = FILTERS[view]?.[key];
    if (!rule || !rule.test(value)) return failure(action, "筛选字段或值不在页面闭集");
    if (currentSemanticView() !== view) return failure(action, `当前不在 ${view} 工作面`);
    patchCurrentParams({ [key]: value }, true);
    await Promise.resolve();
    const observed = new URLSearchParams(window.location.search).get(key)
      ?? ({ act: "all", f: "all", mode: "list", dim: "category", lens: "roster", axis: "bucket" }[key] ?? "");
    return observed === value
      ? { state: "succeeded", action_id: action.id, observation: `已应用筛选 ${key}=${value}` }
      : failure(action, `筛选 observation 不一致:${observed}`);
  }

  if (action.id === "ui.reveal-evidence") {
    const { href } = action.params;
    if (!knownRefs(environment.snapshot).has(href)) return failure(action, "证据引用不在当前裁剪快照中");
    if (isNavigable(href)) {
      const opened = window.open(href, "_blank", "noopener,noreferrer");
      return opened
        ? { state: "succeeded", action_id: action.id, observation: `已打开 ${href}` }
        : failure(action, "浏览器阻止了新窗口");
    }
    const copied = await copyText(href);
    return copied
      ? { state: "succeeded", action_id: action.id, observation: `已复制证据引用 ${href}` }
      : failure(action, "浏览器拒绝复制证据引用");
  }

  const ref = parseResourceObjectRef(action.params.object_ref);
  if (!ref) return failure(action, "对象引用形状非法");
  if (environment.partner && ref.kind !== "project") return failure(action, "当前身份只可打开授权项目对象");
  if (!exists(environment.snapshot, ref)) return failure(action, "对象不存在或当前身份不可见");
  navigateWithParams({
    v: "map",
    kind: domainForResourceObject(ref),
    obj: formatResourceObjectRef(ref),
  });
  await Promise.resolve();
  const params = new URLSearchParams(window.location.search);
  return params.get("v") === "map" && params.get("obj") === formatResourceObjectRef(ref)
    ? { state: "succeeded", action_id: action.id, observation: `已打开 ${formatResourceObjectRef(ref)}` }
    : failure(action, "对象页 observation 与请求不一致");
}
