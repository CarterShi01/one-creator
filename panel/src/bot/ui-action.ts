import type { Principal } from "../principal.js";
import type { UiActionProposal } from "../../../contract/ui-action.js";

const NAVIGATION_INTENT = /(?:带我去|打开|进入|跳到|导航到|前往|go to|open)/i;
const OBJECT_REF = /\b(area|goal|project|role|team-resource|infra):([a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?)\b/i;
const EVIDENCE_INTENT = /(?:查看|打开|复制|给我看).{0,8}(?:证据|引用)/;
const EVIDENCE_REF = /\b(?:https|project|task|artifact|records|memory|runlog|kanban|repo|brain-mcp):\/\/[A-Za-z0-9][A-Za-z0-9._~:/#@+-]{0,497}/i;

const TARGETS = [
  { view: "onboarding", words: ["接入", "新手", "onboarding"] },
  { view: "records", words: ["记录", "回执", "审计", "records"] },
  { view: "runs", words: ["运行", "工作项", "任务", "task", "run"] },
  { view: "goals", words: ["目标", "领域", "goal", "area"] },
  { view: "projects", words: ["项目", "project"] },
  { view: "team", words: ["团队", "角色", "team", "agent"] },
  { view: "infra", words: ["基础设施", "基建", "infra", "machine", "hand"] },
  { view: "map", words: ["地图", "map"] },
  { view: "home", words: ["收件箱", "首页", "消息", "home", "inbox"] },
] as const;

const PARTNER_VIEWS = new Set(["home", "runs", "records", "map", "projects"]);
const FILTERS = [
  { pattern: /只看.{0,4}等我拍板/, view: "home", key: "act", value: "decide", description: "收件箱只看等我拍板" },
  { pattern: /只看.{0,4}该我知道/, view: "home", key: "act", value: "know", description: "收件箱只看该我知道" },
  { pattern: /只看.{0,4}可忽略/, view: "home", key: "act", value: "noise", description: "收件箱只看可忽略" },
  { pattern: /只看.{0,4}基建(?:消息)?/, view: "home", key: "f", value: "infra", description: "收件箱只看基建消息" },
  { pattern: /按领域.{0,4}(?:看|分组).{0,4}项目/, view: "projects", key: "dim", value: "area", description: "项目按领域分组" },
  { pattern: /按职能.{0,4}(?:看|分组).{0,4}项目/, view: "projects", key: "dim", value: "division", description: "项目按职能分组" },
  { pattern: /团队.{0,4}体检/, view: "team", key: "lens", value: "health", description: "打开团队体检镜头" },
  { pattern: /(?:基建|基础设施).{0,4}缺口/, view: "infra", key: "axis", value: "gap", description: "基础设施按缺口查看" },
] as const;

function proposalId(call: UiActionProposal["call"]): string {
  const value = call.id === "ui.navigate" ? call.params.view
    : call.id === "ui.select-object" ? call.params.object_ref
      : call.id === "ui.apply-filter" ? `${call.params.view}-${call.params.key}-${call.params.value}`
        : call.params.href;
  return `ui-${call.id.slice(3)}-${value.replaceAll(/[^a-zA-Z0-9._-]/g, "-")}`;
}

export function proposeUiActions(question: string, principal: Principal): UiActionProposal[] {
  const text = question.trim();
  const filter = FILTERS.find((item) => item.pattern.test(text));
  if (filter) {
    if (principal.kind === "partner" && !PARTNER_VIEWS.has(filter.view)) return [];
    const call = {
      id: "ui.apply-filter" as const,
      params: { view: filter.view, key: filter.key, value: filter.value },
    };
    return [{ id: proposalId(call), label: "帮我操作", description: filter.description, call }];
  }

  const evidence = EVIDENCE_REF.exec(text)?.[0];
  if (evidence && EVIDENCE_INTENT.test(text)) {
    const call = { id: "ui.reveal-evidence" as const, params: { href: evidence, label: "证据" } };
    return [{ id: proposalId(call), label: "帮我操作", description: `查看 ${evidence}`, call }];
  }

  if (!NAVIGATION_INTENT.test(text)) return [];

  const object = OBJECT_REF.exec(text);
  if (object) {
    const objectRef = `${object[1].toLowerCase()}:${object[2].toLowerCase()}`;
    if (principal.kind === "partner" && !objectRef.startsWith("project:")) return [];
    const call = { id: "ui.select-object" as const, params: { object_ref: objectRef } };
    return [{
      id: proposalId(call),
      label: "帮我操作",
      description: `打开 ${objectRef}`,
      call,
    }];
  }

  const normalized = text.toLocaleLowerCase();
  const target = TARGETS.find((item) => item.words.some((word) => normalized.includes(word.toLocaleLowerCase())));
  if (!target || (principal.kind === "partner" && !PARTNER_VIEWS.has(target.view))) return [];
  const call = { id: "ui.navigate" as const, params: { view: target.view } };
  return [{
    id: proposalId(call),
    label: "帮我操作",
    description: `前往${target.words[0]}`,
    call,
  }];
}
