import type { CockpitSnapshot } from "../../contract/cockpit.js";
import type { Intent } from "../../contract/intent.js";
import type {
  CreationDraft,
  CreationKind,
  CreationOption,
  CreationQuestion,
  CreationStepRequest,
  CreationStepResult,
  ProjectCreationDraft,
  WorkItemCreationDraft,
} from "../../contract/creation.js";
import { PROJECT_CATEGORY_VALUES } from "../../contract/creation.js";
import {
  WORK_ITEM_HORIZON_VALUES,
  WORK_ITEM_IMPACT_VALUES,
  WORK_ITEM_INTENT_VALUES,
  WORK_ITEM_KIND_VALUES,
  WORK_ITEM_RISK_VALUES,
  WORK_ITEM_SOURCE_VALUES,
  WORK_ITEM_URGENCY_VALUES,
} from "../../contract/work-item.js";
import { SLUG_RE } from "../../contract/intent.js";
import { complete } from "./ask.js";
import { accept as acceptIntent } from "./intents.js";
import { acceptWorkItemCreate } from "./work-items.js";

type Accepted<T> = { ok: true; value: T } | { ok: false; reason: string };

export const WORK_ITEM_CREATION_PROMPT = `你是 OC 的 WorkItem 创建编译器,不是执行器。

WorkItem 是人分辨率的粗粒度工作对象,线上的协议表示是 Brain-owned A2A Task。
它不是 HermesCard、不是 Workflow 节点,本阶段不创建 backend、DAG、依赖或 coordinator。

输入包含 current_draft、pending_field、allowed_options 与 user_message。你的唯一工作是从
user_message 中提取可确定的信息,输出一个 JSON patch。只允许这些字段:
title, objective, project_ref, goal_refs, assigned_agent_ref, success_criteria, constraints,
labels(kind,intent,source,impact,urgency,risk,horizon,tags)。

规则:
· ref 和受控 label 只能逐字使用 allowed_options 中的 value,绝不发明。
· success_criteria / constraints / goal_refs / tags 必须是字符串数组。
· 不确定就不写;不得用占位符补齐。
· 不输出 request_id、createdByRef、execution、backendRef、nativeRefs 或任何未列字段。
· 只输出 {"patch":{...}},不要解释、不要代码块。`;

export const PROJECT_CREATION_PROMPT = `你是 OC 的 Project 声明创建编译器,不是执行器。

项目最终由既有 project_upsert 写入 project/core/<slug>.yaml。输入包含 current_draft、
pending_field、allowed_options 与 user_message。你的唯一工作是提取确定信息并输出 JSON patch。
只允许字段:slug,title,content,area,goals,category,division。

规则:
· area/goals/category/division 只能逐字使用 allowed_options 中的 value,绝不发明。
· slug 是小写稳定标识;content 是给人和 Agent 路由用的一句话项目描述。
· goals 是字符串数组,维护型项目可以为空。
· 不输出 exposure/status/budget/board/substrate/local_workdir;这些不是此入口可写数据。
· 不确定就不写,不得用占位符补齐。
· 只输出 {"patch":{...}},不要解释、不要代码块。`;

const CREATION_REQUEST_KEYS = new Set(["kind", "draft", "message", "field", "answer"]);
const WORK_ITEM_KEYS = new Set([
  "title", "objective", "project_ref", "goal_refs", "assigned_agent_ref",
  "success_criteria", "constraints", "labels",
]);
const WORK_ITEM_LABEL_KEYS = new Set([
  "kind", "intent", "source", "impact", "urgency", "risk", "horizon", "tags",
]);
const PROJECT_KEYS = new Set(["slug", "title", "content", "area", "goals", "category", "division"]);
const CHOICE_FIELDS = new Set([
  "project_ref", "goal_refs", "assigned_agent_ref",
  "labels.kind", "labels.intent", "labels.source", "labels.impact", "labels.urgency", "labels.risk", "labels.horizon",
  "area", "goals", "category", "division",
]);

const LABELS: Record<string, string> = {
  requirement: "需求", feature: "功能", bugfix: "缺陷修复", research: "研究", experiment: "实验",
  decision: "决策", operation: "运营动作", maintenance: "维护", migration: "迁移", incident: "事故处置",
  security: "安全", compliance: "合规", documentation: "文档", refactor: "重构", performance: "性能",
  quality: "质量", support: "支持", content: "内容", growth: "增长", integration: "集成",
  automation: "自动化", deprecation: "退役", procurement: "采购", governance: "治理",
  build: "构建", repair: "修复", validate: "验证", learn: "学习", decide: "做决定", operate: "运营",
  protect: "保护", simplify: "简化", communicate: "沟通", grow: "增长",
  founder: "创始人", customer: "客户", partner: "合作伙伴", agent: "Agent", monitor: "监控",
  schedule: "计划触发", workflow: "工作流", external: "外部",
  critical: "关键", high: "高", medium: "中", low: "低", negligible: "可忽略", none: "无",
  immediate: "立即", soon: "尽快", normal: "正常", whenever: "以后再说",
  today: "今天", "this-week": "本周", "this-cycle": "本周期", "this-quarter": "本季度", later: "以后",
  os: "OC 系统", venture: "对外产品", knowledge: "知识", ops: "运营", lab: "实验",
};

function option(value: string, label?: string, description?: string): CreationOption {
  return { value, label: label ?? LABELS[value] ?? value, ...(description ? { description } : {}) };
}

function object(raw: unknown): Record<string, unknown> | null {
  return raw != null && typeof raw === "object" && !Array.isArray(raw) ? raw as Record<string, unknown> : null;
}

function stripFence(raw: string): string {
  return raw.trim().replace(/^```(?:json)?\s*/i, "").replace(/```\s*$/, "").trim();
}

function stringValue(raw: unknown, field: string, max: number): Accepted<string> {
  if (typeof raw !== "string") return { ok: false, reason: `${field} 必须是字符串` };
  const value = raw.trim();
  if (!value || value.length > max) return { ok: false, reason: `${field} 长度须为 1-${max}` };
  return { ok: true, value };
}

function stringList(raw: unknown, field: string, maxItems = 64, maxLength = 2000): Accepted<string[]> {
  if (!Array.isArray(raw) || raw.length > maxItems) return { ok: false, reason: `${field} 必须是最多 ${maxItems} 项数组` };
  const values: string[] = [];
  for (const item of raw) {
    const checked = stringValue(item, field, maxLength);
    if (!checked.ok) return checked;
    values.push(checked.value);
  }
  if (new Set(values).size !== values.length) return { ok: false, reason: `${field} 不可重复` };
  return { ok: true, value: values };
}

function enumValue(raw: unknown, field: string, values: readonly string[]): Accepted<string> {
  if (typeof raw !== "string" || !values.includes(raw)) return { ok: false, reason: `${field} 不在受控值域` };
  return { ok: true, value: raw };
}

function assignString(target: Record<string, unknown>, source: Record<string, unknown>, field: string, max: number): Accepted<null> {
  if (source[field] == null) return { ok: true, value: null };
  const checked = stringValue(source[field], field, max);
  if (!checked.ok) return checked;
  target[field] = checked.value;
  return { ok: true, value: null };
}

function assignList(target: Record<string, unknown>, source: Record<string, unknown>, field: string, maxItems = 64, maxLength = 2000): Accepted<null> {
  if (source[field] == null) return { ok: true, value: null };
  const checked = stringList(source[field], field, maxItems, maxLength);
  if (!checked.ok) return checked;
  target[field] = checked.value;
  return { ok: true, value: null };
}

function workItemOptions(snapshot: CockpitSnapshot): Record<string, CreationOption[]> {
  return {
    project_ref: snapshot.projects.flatMap((group) => group.projects)
      .map((project) => option(`project://${project.slug}`, project.title, project.description)),
    goal_refs: snapshot.goals.filter((goal) => goal.status === "active")
      .map((goal) => option(`goal://${goal.slug}`, goal.title, goal.why)),
    assigned_agent_ref: (snapshot.team.portal?.roster ?? [])
      .map((role) => option(`agent://${role.name}`, role.name, role.does)),
    "labels.kind": WORK_ITEM_KIND_VALUES.map((value) => option(value)),
    "labels.intent": WORK_ITEM_INTENT_VALUES.map((value) => option(value)),
    "labels.source": WORK_ITEM_SOURCE_VALUES.map((value) => option(value)),
    "labels.impact": WORK_ITEM_IMPACT_VALUES.map((value) => option(value)),
    "labels.urgency": WORK_ITEM_URGENCY_VALUES.map((value) => option(value)),
    "labels.risk": WORK_ITEM_RISK_VALUES.map((value) => option(value)),
    "labels.horizon": WORK_ITEM_HORIZON_VALUES.map((value) => option(value)),
  };
}

function projectOptions(snapshot: CockpitSnapshot): Record<string, CreationOption[]> {
  return {
    area: snapshot.areas.filter((area) => area.status === "active")
      .map((area) => option(area.slug, area.title, area.why)),
    goals: snapshot.goals.filter((goal) => goal.status === "active")
      .map((goal) => option(goal.slug, goal.title, goal.why)),
    category: PROJECT_CATEGORY_VALUES.map((value) => option(value)),
    division: snapshot.team.divisions.map((division) => option(division.key, division.label)),
  };
}

function sanitizeWorkItem(snapshot: CockpitSnapshot, raw: unknown): Accepted<WorkItemCreationDraft> {
  const source = object(raw ?? {});
  if (!source) return { ok: false, reason: "WorkItem draft 必须是对象" };
  const extra = Object.keys(source).filter((key) => !WORK_ITEM_KEYS.has(key));
  if (extra.length) return { ok: false, reason: `WorkItem draft 含未知字段:${extra.join(",")}` };
  const out: Record<string, unknown> = {};
  for (const [field, max] of [["title", 160], ["objective", 8000], ["project_ref", 256], ["assigned_agent_ref", 320]] as const) {
    const checked = assignString(out, source, field, max);
    if (!checked.ok) return checked;
  }
  for (const [field, maxItems, maxLength] of [["goal_refs", 64, 256], ["success_criteria", 64, 2000], ["constraints", 64, 2000]] as const) {
    const checked = assignList(out, source, field, maxItems, maxLength);
    if (!checked.ok) return checked;
  }

  const options = workItemOptions(snapshot);
  for (const field of ["project_ref", "assigned_agent_ref"] as const) {
    if (out[field] != null && !options[field].some((item) => item.value === out[field])) {
      return { ok: false, reason: `${field} 不在当前 authority 选项中` };
    }
  }
  if (out.goal_refs != null && (out.goal_refs as string[]).some((value) => !options.goal_refs.some((item) => item.value === value))) {
    return { ok: false, reason: "goal_refs 含未知 Goal" };
  }

  if (source.labels != null) {
    const labels = object(source.labels);
    if (!labels) return { ok: false, reason: "labels 必须是对象" };
    const labelExtra = Object.keys(labels).filter((key) => !WORK_ITEM_LABEL_KEYS.has(key));
    if (labelExtra.length) return { ok: false, reason: `labels 含未知维度:${labelExtra.join(",")}` };
    const clean: Record<string, unknown> = {};
    for (const [field, values] of [
      ["kind", WORK_ITEM_KIND_VALUES], ["intent", WORK_ITEM_INTENT_VALUES], ["source", WORK_ITEM_SOURCE_VALUES],
      ["impact", WORK_ITEM_IMPACT_VALUES], ["urgency", WORK_ITEM_URGENCY_VALUES], ["risk", WORK_ITEM_RISK_VALUES],
      ["horizon", WORK_ITEM_HORIZON_VALUES],
    ] as const) {
      if (labels[field] == null) continue;
      const checked = enumValue(labels[field], `labels.${field}`, values);
      if (!checked.ok) return checked;
      clean[field] = checked.value;
    }
    if (labels.tags != null) {
      const checked = stringList(labels.tags, "labels.tags", 32, 64);
      if (!checked.ok) return checked;
      if (checked.value.some((tag) => !/^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$/.test(tag))) {
        return { ok: false, reason: "labels.tags 须为小写 slug" };
      }
      clean.tags = checked.value;
    }
    out.labels = clean;
  }
  return { ok: true, value: out as WorkItemCreationDraft };
}

function sanitizeProject(snapshot: CockpitSnapshot, raw: unknown): Accepted<ProjectCreationDraft> {
  const source = object(raw ?? {});
  if (!source) return { ok: false, reason: "Project draft 必须是对象" };
  const extra = Object.keys(source).filter((key) => !PROJECT_KEYS.has(key));
  if (extra.length) return { ok: false, reason: `Project draft 含未知字段:${extra.join(",")}` };
  const out: Record<string, unknown> = {};
  for (const [field, max] of [["slug", 64], ["title", 80], ["content", 20000], ["area", 64], ["category", 40], ["division", 64]] as const) {
    const checked = assignString(out, source, field, max);
    if (!checked.ok) return checked;
  }
  const goals = assignList(out, source, "goals", 64, 64);
  if (!goals.ok) return goals;
  if (out.slug != null && !SLUG_RE.test(String(out.slug))) return { ok: false, reason: "slug 非法" };

  const options = projectOptions(snapshot);
  for (const field of ["area", "category", "division"] as const) {
    if (out[field] != null && !options[field].some((item) => item.value === out[field])) {
      return { ok: false, reason: `${field} 不在当前 authority 选项中` };
    }
  }
  if (out.goals != null && (out.goals as string[]).some((value) => !options.goals.some((item) => item.value === value))) {
    return { ok: false, reason: "goals 含未知 Goal" };
  }
  return { ok: true, value: out as ProjectCreationDraft };
}

export function sanitizeCreationDraft(snapshot: CockpitSnapshot, kind: CreationKind, raw: unknown): Accepted<CreationDraft> {
  return kind === "work-item" ? sanitizeWorkItem(snapshot, raw) : sanitizeProject(snapshot, raw);
}

export function acceptProjectCreate(snapshot: CockpitSnapshot, raw: unknown): Accepted<Intent> {
  const checked = sanitizeProject(snapshot, raw);
  if (!checked.ok) return checked;
  const project = checked.value;
  for (const field of ["slug", "title", "content", "area", "category"] as const) {
    if (!project[field]) return { ok: false, reason: `新建项目缺 ${field}` };
  }
  if (snapshot.projects.some((group) => group.projects.some((item) => item.slug === project.slug))) {
    return { ok: false, reason: `项目 '${project.slug}' 已存在;新建入口不会覆盖已有声明` };
  }
  const accepted = acceptIntent({ target: "project", ...project, goals: project.goals ?? [] });
  return accepted.ok ? { ok: true, value: accepted.intent } : { ok: false, reason: accepted.reason };
}

export function acceptCreationStepRequest(raw: unknown): Accepted<CreationStepRequest> {
  const source = object(raw);
  if (!source) return { ok: false, reason: "创建请求必须是对象" };
  const extra = Object.keys(source).filter((key) => !CREATION_REQUEST_KEYS.has(key));
  if (extra.length) return { ok: false, reason: `创建请求含未知字段:${extra.join(",")}` };
  if (source.kind !== "work-item" && source.kind !== "project") return { ok: false, reason: "未知创建类型" };
  if (source.draft != null && object(source.draft) == null) return { ok: false, reason: "draft 必须是对象" };
  if (source.message != null && typeof source.message !== "string") return { ok: false, reason: "message 必须是字符串" };
  if (source.field != null && (typeof source.field !== "string" || source.field.length > 80)) {
    return { ok: false, reason: "field 必须是最多 80 字的字符串" };
  }
  if (source.answer != null) {
    const valid = typeof source.answer === "string"
      || (Array.isArray(source.answer)
        && source.answer.length <= 64
        && source.answer.every((item) => typeof item === "string"));
    if (!valid) return { ok: false, reason: "answer 必须是字符串或最多 64 项字符串数组" };
  }
  return { ok: true, value: source as unknown as CreationStepRequest };
}

export function parseCreationPatch(raw: string, kind: CreationKind): Accepted<Record<string, unknown>> {
  let parsed: unknown;
  try {
    parsed = JSON.parse(stripFence(raw));
  } catch {
    return { ok: false, reason: "创建编译器没有返回合法 JSON" };
  }
  const envelope = object(parsed);
  const patch = object(envelope?.patch);
  if (!envelope || !patch || Object.keys(envelope).some((key) => key !== "patch")) {
    return { ok: false, reason: "创建编译器必须只返回 patch 对象" };
  }
  const allowed = kind === "work-item" ? WORK_ITEM_KEYS : PROJECT_KEYS;
  const extra = Object.keys(patch).filter((key) => !allowed.has(key));
  if (extra.length) return { ok: false, reason: `创建 patch 含未知字段:${extra.join(",")}` };
  return { ok: true, value: patch };
}

function fieldValue(draft: CreationDraft, field: string): unknown {
  if (!field.startsWith("labels.")) return (draft as Record<string, unknown>)[field];
  return (draft as WorkItemCreationDraft).labels?.[field.slice("labels.".length) as keyof WorkItemCreationDraft["labels"]];
}

function mergeDraft(kind: CreationKind, current: CreationDraft, patch: Record<string, unknown>): Record<string, unknown> {
  const merged = { ...(current as Record<string, unknown>), ...patch };
  if (kind === "work-item" && patch.labels != null) {
    merged.labels = {
      ...((current as WorkItemCreationDraft).labels ?? {}),
      ...(object(patch.labels) ?? {}),
    };
  }
  return merged;
}

function requiredQuestion(snapshot: CockpitSnapshot, kind: CreationKind, draft: CreationDraft): CreationQuestion | null {
  const options = kind === "work-item" ? workItemOptions(snapshot) : projectOptions(snapshot);
  const specs: CreationQuestion[] = kind === "work-item" ? [
    { field: "title", prompt: "这项工作用什么短标题？", input: "text" },
    { field: "objective", prompt: "它要改变什么，完成后的现实应是什么？", input: "textarea" },
    { field: "project_ref", prompt: "它归属哪个项目？", input: "single", options: options.project_ref },
    { field: "assigned_agent_ref", prompt: "由哪个 Agent 对结果负责？", input: "single", options: options.assigned_agent_ref },
    { field: "success_criteria", prompt: "给出至少一条可验证的成功判据，每行一条。", input: "textarea" },
    { field: "labels.kind", prompt: "这项工作的性质是什么？", input: "single", options: options["labels.kind"] },
    { field: "labels.intent", prompt: "这次工作的主要意图是什么？", input: "single", options: options["labels.intent"] },
    { field: "labels.source", prompt: "这项工作最初从哪里产生？", input: "single", options: options["labels.source"] },
    { field: "labels.impact", prompt: "完成或不完成的影响有多大？", input: "single", options: options["labels.impact"] },
    { field: "labels.urgency", prompt: "时间紧迫度如何？", input: "single", options: options["labels.urgency"] },
    { field: "labels.risk", prompt: "执行风险如何？", input: "single", options: options["labels.risk"] },
    { field: "labels.horizon", prompt: "希望在哪个时间尺度收束？", input: "single", options: options["labels.horizon"] },
  ] : [
    { field: "slug", prompt: "项目的稳定 slug 是什么？", input: "text" },
    { field: "title", prompt: "项目的人读名称是什么？", input: "text" },
    { field: "content", prompt: "用一句话说明这个项目负责什么，以及什么工作该路由到这里。", input: "textarea" },
    { field: "area", prompt: "这个项目归属哪个长期领域？", input: "single", options: options.area },
    { field: "category", prompt: "这个项目属于哪种性质？", input: "single", options: options.category },
  ];
  return specs.find((spec) => {
    const value = fieldValue(draft, spec.field);
    return value == null || value === "" || (Array.isArray(value) && value.length === 0);
  }) ?? null;
}

export function nextCreationStep(snapshot: CockpitSnapshot, kind: CreationKind, raw: unknown): Accepted<CreationStepResult> {
  const checked = sanitizeCreationDraft(snapshot, kind, raw);
  if (!checked.ok) return checked;
  const draft = checked.value;
  const question = requiredQuestion(snapshot, kind, draft);
  if (question) return { ok: true, value: { type: "creation_question", kind, draft, question } };

  if (kind === "work-item") {
    const item = draft as WorkItemCreationDraft;
    const full = acceptWorkItemCreate(snapshot, {
      request_id: "wi-00000000-0000-4000-8000-000000000000",
      ...item,
      goal_refs: item.goal_refs ?? [],
      constraints: item.constraints ?? [],
      labels: { ...item.labels, tags: item.labels?.tags ?? [] },
    });
    if (!full.ok) return { ok: false, reason: full.reason };
  } else {
    const full = acceptProjectCreate(snapshot, draft);
    if (!full.ok) return { ok: false, reason: full.reason };
  }
  return { ok: true, value: { type: "creation_ready", kind, draft } };
}

function deterministicChoice(snapshot: CockpitSnapshot, request: CreationStepRequest): Accepted<Record<string, unknown>> | null {
  if (!request.field || request.answer == null) return null;
  const options = request.kind === "work-item" ? workItemOptions(snapshot) : projectOptions(snapshot);
  const allowed = options[request.field];
  if (!allowed) return null;
  const values = Array.isArray(request.answer) ? request.answer : [request.answer];
  if (values.some((value) => !allowed.some((candidate) => candidate.value === value))) {
    return { ok: false, reason: `${request.field} 选择不在当前选项中` };
  }
  const value: unknown = request.field === "goal_refs" || request.field === "goals" ? values : values[0];
  if (!request.field.startsWith("labels.")) return { ok: true, value: { [request.field]: value } };
  return { ok: true, value: { labels: { [request.field.slice("labels.".length)]: value } } };
}

export function creationStepNeedsModel(request: CreationStepRequest): boolean {
  if (typeof request.message === "string" && request.message.trim()) return true;
  return request.answer != null && (!request.field || !CHOICE_FIELDS.has(request.field));
}

export async function compileCreationStep(snapshot: CockpitSnapshot, request: CreationStepRequest): Promise<Accepted<CreationStepResult>> {
  if (request.kind !== "work-item" && request.kind !== "project") return { ok: false, reason: "未知创建类型" };
  const current = sanitizeCreationDraft(snapshot, request.kind, request.draft ?? {});
  if (!current.ok) return current;

  let patch = deterministicChoice(snapshot, request);
  if (patch == null) {
    const message = String(request.message ?? request.answer ?? "").trim();
    if (!message) return nextCreationStep(snapshot, request.kind, current.value);
    const allowedOptions = request.kind === "work-item" ? workItemOptions(snapshot) : projectOptions(snapshot);
    const raw = await complete(
      request.kind === "work-item" ? WORK_ITEM_CREATION_PROMPT : PROJECT_CREATION_PROMPT,
      JSON.stringify({
        current_draft: current.value,
        pending_field: request.field ?? null,
        allowed_options: allowedOptions,
        user_message: message,
      }),
      900,
    );
    patch = parseCreationPatch(raw, request.kind);
  }
  if (!patch.ok) return patch;
  return nextCreationStep(snapshot, request.kind, mergeDraft(request.kind, current.value, patch.value));
}
