import { randomUUID } from "node:crypto";
import type { CockpitSnapshot } from "../../contract/cockpit.js";
import type { AskContext } from "../../contract/consult.js";
import type {
  ChangeField,
  ChangePreview,
  CommandEnvelope,
  ContextRef,
  InteractionResult,
  IntentProposal,
} from "../../contract/interaction.js";
import { INTENT_READONLY_FIELDS, type Intent } from "../../contract/intent.js";
import { complete, contextFor } from "./ask.js";
import { accept } from "./intents.js";

const COMPILER_PROMPT = `你是 OC Cockpit 的声明变更编译器,不是执行器。把用户原话编译成一个 JSON 草案。

只支持五种 target:area | goal | project | team | memory。只支持 upsert。
允许字段:
· 通用:target,slug,title,content
· area:standard,objects
· goal:area,horizon,success
· project:area,goals,category,division
· team:scope(resource|role)
· memory:scope 必须是 project

严禁字段:budget,status,exposure。用户要求它们时仍原样输出该字段,让确定性校验器明确拒绝,不要偷偷忽略。
不准猜 slug、area、scope 或 content。缺关键值时输出:
{"type":"clarify","question":"只问一个最小问题","missing":["字段"]}

可以编译时只输出一个 JSON 对象,不要代码块、不要解释:
{"type":"change","target":"goal","slug":"...","title":"...","content":"为什么","area":"...","horizon":"YYYY-Qn","success":["..."]}

content 的语义:area=永久理由,goal=本季 why,project=description,team=不含 name 的 YAML 映射正文,memory=要沉淀的正文。`;

const CANDIDATE_KEYS = new Set([
  "type",
  "target",
  "op",
  "slug",
  "title",
  "content",
  "scope",
  "category",
  "division",
  "area",
  "horizon",
  "success",
  "standard",
  "objects",
  "goals",
  ...INTENT_READONLY_FIELDS,
]);

function stripFence(raw: string): string {
  return raw.trim().replace(/^```(?:json)?\s*/i, "").replace(/```\s*$/, "").trim();
}

function contextRefs(context?: AskContext): ContextRef[] {
  if (!context) return [];
  const refs: ContextRef[] = [{ kind: "view", id: context.view, label: context.view }];
  if (!context.selection) return refs;

  const kind: ContextRef["kind"] =
    context.view === "goals"
      ? "area"
      : context.view === "projects"
        ? "project"
        : context.view === "team"
          ? "team"
          : context.view === "infra"
            ? "infra"
            : "view";
  refs.push({ kind, id: context.selection, label: context.selection });
  return refs;
}

export function toProposal(intent: Intent): IntentProposal {
  return {
    target: intent.target,
    op: "upsert",
    content: intent.content,
    ...(intent.target === "memory" || intent.target === "team" ? { scope: intent.scope } : {}),
    ...(intent.slug ? { slug: intent.slug } : {}),
    ...(intent.title ? { title: intent.title } : {}),
    ...(intent.category ? { category: intent.category } : {}),
    ...(intent.division ? { division: intent.division } : {}),
    ...(intent.area ? { area: intent.area } : {}),
    ...(intent.horizon ? { horizon: intent.horizon } : {}),
    ...(intent.success ? { success: intent.success } : {}),
    ...(intent.standard ? { standard: intent.standard } : {}),
    ...(intent.objects ? { objects: intent.objects } : {}),
    ...(intent.goals ? { goals: intent.goals } : {}),
  };
}

interface ExistingObject {
  mode: ChangePreview["mode"];
  values: Record<string, unknown>;
}

function existingObject(snapshot: CockpitSnapshot, proposal: IntentProposal): ExistingObject {
  const slug = proposal.slug ?? "";
  if (proposal.target === "area") {
    const item = snapshot.areas.find((area) => area.slug === slug);
    return item
      ? { mode: "update", values: { title: item.title, objects: item.objects } }
      : { mode: "create", values: {} };
  }
  if (proposal.target === "goal") {
    const item = snapshot.goals.find((goal) => goal.slug === slug);
    return item
      ? { mode: "update", values: { title: item.title, area: item.area, horizon: item.horizon } }
      : { mode: "create", values: {} };
  }
  if (proposal.target === "project") {
    const item = snapshot.projects.flatMap((group) => group.projects).find((project) => project.slug === slug);
    return item
      ? {
          mode: "update",
          values: {
            title: item.title,
            content: item.description,
            category: item.category,
            division: item.division,
            area: item.area,
            goals: item.goals,
          },
        }
      : { mode: "create", values: {} };
  }
  if (proposal.target === "team") {
    const portal = snapshot.team.portal;
    if (!portal) return { mode: "unknown", values: {} };
    const found =
      proposal.scope === "role"
        ? portal.roster.some((role) => role.name === slug)
        : portal.resources.some((resource) => resource.name === slug);
    return { mode: found ? "update" : "create", values: {} };
  }
  return { mode: "unknown", values: {} };
}

function previewFor(snapshot: CockpitSnapshot, proposal: IntentProposal): ChangePreview {
  const existing = existingObject(snapshot, proposal);
  const fields: ChangeField[] = [];
  const hidden = new Set(["target", "op", "slug"]);

  for (const [field, after] of Object.entries(proposal)) {
    if (hidden.has(field) || after === undefined) continue;
    if (existing.mode === "create") {
      fields.push({ field, before: { state: "missing" }, after });
    } else if (Object.hasOwn(existing.values, field)) {
      const before = existing.values[field];
      fields.push({
        field,
        before: before === undefined ? { state: "unset" } : { state: "known", value: before },
        after,
      });
    } else {
      fields.push({ field, before: { state: "unknown" }, after });
    }
  }

  const unknown = fields.some((field) => field.before.state === "unknown");
  return {
    target: proposal.target,
    slug: proposal.slug ?? "",
    mode: existing.mode,
    fields,
    ...(unknown ? { warning: "部分旧值不在 metadata read-model 中;这里只展示将写入的字段,不冒充完整 diff。" } : {}),
  };
}

function missingFor(snapshot: CockpitSnapshot, candidate: Record<string, unknown>): string[] {
  const missing: string[] = [];
  const target = String(candidate.target ?? "");
  const slug = String(candidate.slug ?? "").trim();
  if (!target) missing.push("target");
  if (!slug) missing.push("slug");
  if (!String(candidate.content ?? "").trim()) missing.push("content");
  if (target === "team" && candidate.scope !== "resource" && candidate.scope !== "role") missing.push("scope");

  const exists = target === "area"
    ? snapshot.areas.some((area) => area.slug === slug)
    : target === "goal"
      ? snapshot.goals.some((goal) => goal.slug === slug)
      : target === "project"
        ? snapshot.projects.some((group) => group.projects.some((project) => project.slug === slug))
        : true;

  if (!exists && (target === "goal" || target === "project") && !candidate.area) missing.push("area");
  if (!exists && target === "goal") {
    if (!candidate.horizon) missing.push("horizon");
    if (!Array.isArray(candidate.success) || candidate.success.length === 0) missing.push("success");
  }
  if (!exists && target === "area") {
    if (!candidate.standard) missing.push("standard");
    if (!Array.isArray(candidate.objects) || candidate.objects.length === 0) missing.push("objects");
  }
  return [...new Set(missing)];
}

function candidateShapeError(candidate: Record<string, unknown>): string | null {
  const strings = ["target", "op", "slug", "title", "content", "scope", "category", "division", "area", "horizon", "standard"];
  for (const field of strings) {
    if (candidate[field] != null && typeof candidate[field] !== "string") {
      return `${field} 必须是字符串`;
    }
  }
  for (const field of ["success", "objects", "goals"]) {
    const value = candidate[field];
    if (value == null) continue;
    if (!Array.isArray(value) || value.some((item) => typeof item !== "string")) {
      return `${field} 必须是字符串数组`;
    }
  }
  return null;
}

export function parseInteractionCandidate(
  raw: string,
  snapshot: CockpitSnapshot,
  utterance: string,
  context?: AskContext,
): InteractionResult {
  let parsed: unknown;
  try {
    parsed = JSON.parse(stripFence(raw));
  } catch {
    return { type: "rejected", reason: "本地 LLM 没有返回合法 JSON;没有执行任何写入。" };
  }
  if (parsed == null || typeof parsed !== "object" || Array.isArray(parsed)) {
    return { type: "rejected", reason: "变更草案必须是 JSON 对象;没有执行任何写入。" };
  }

  const candidate = parsed as Record<string, unknown>;
  if (candidate.type === "clarify") {
    const question = String(candidate.question ?? "请补齐这次变更的关键字段").slice(0, 300);
    const missing = Array.isArray(candidate.missing)
      ? candidate.missing.map((field) => String(field).slice(0, 40)).slice(0, 10)
      : [];
    return { type: "clarify", question, missing };
  }

  const extras = Object.keys(candidate).filter((key) => !CANDIDATE_KEYS.has(key));
  if (extras.length) {
    return { type: "rejected", reason: `草案含未知字段:${extras.join(" / ")}`, fields: extras };
  }

  const forbidden = INTENT_READONLY_FIELDS.filter((field) => candidate[field] != null);
  if (forbidden.length) {
    return {
      type: "rejected",
      reason: `字段不可写:${forbidden.join(" / ")} —— 它们是控制器,只能创始人在私域修改。`,
      fields: [...forbidden],
    };
  }

  if (candidate.type !== "change") {
    return { type: "rejected", reason: `草案 type 只允许 change | clarify,收到:${String(candidate.type ?? "空")}` };
  }

  const shapeError = candidateShapeError(candidate);
  if (shapeError) return { type: "rejected", reason: shapeError };

  const target = String(candidate.target ?? "");
  const area = typeof candidate.area === "string" ? candidate.area : null;
  if ((target === "goal" || target === "project") && area && snapshot.areas.length > 0) {
    const active = snapshot.areas.some((item) => item.slug === area && item.status === "active");
    if (!active) {
      return { type: "rejected", reason: `area '${area}' 不在当前 active 领域闭集`, fields: ["area"] };
    }
  }
  if (target === "project" && Array.isArray(candidate.goals) && snapshot.goals.length > 0) {
    const invalid = candidate.goals.filter(
      (slug) => !snapshot.goals.some((goal) => goal.slug === slug && goal.status === "active"),
    );
    if (invalid.length) {
      return { type: "rejected", reason: `goals 含非 active 目标:${invalid.join(" / ")}`, fields: ["goals"] };
    }
  }

  const missing = missingFor(snapshot, candidate);
  if (missing.length) {
    return { type: "clarify", question: `还缺 ${missing.join("、")},请补充后再生成草案。`, missing };
  }

  const checked = accept(candidate);
  if (!checked.ok) return { type: "rejected", reason: checked.reason };

  const proposal = toProposal(checked.intent);
  const command: CommandEnvelope = {
    id: `cmd-${new Date().toISOString().slice(0, 10).replace(/-/g, "")}-${randomUUID().slice(0, 8)}`,
    utterance,
    kind: proposal.target === "memory" ? "remember" : "declare",
    context: contextRefs(context),
    desired_outcome: proposal.content,
    route: "intent",
    requires_confirmation: true,
  };

  return { type: "change_draft", command, proposal, preview: previewFor(snapshot, proposal) };
}

export async function compileInteraction(
  snapshot: CockpitSnapshot,
  utterance: string,
  context?: AskContext,
): Promise<InteractionResult> {
  const raw = await complete(
    COMPILER_PROMPT,
    `${contextFor(snapshot)}\n\n# 当前视野\n${JSON.stringify(context ?? {})}\n\n---\n用户原话:${utterance}`,
    900,
  );
  return parseInteractionCandidate(raw, snapshot, utterance, context);
}
