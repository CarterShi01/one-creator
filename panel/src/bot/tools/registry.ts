import {
  CONSULT_PROFILES,
  CONSULT_TASKS,
} from "../../../../contract/consult.js";
import {
  WORK_ITEM_HORIZON_VALUES,
  WORK_ITEM_IMPACT_VALUES,
  WORK_ITEM_INTENT_VALUES,
  WORK_ITEM_KIND_VALUES,
  WORK_ITEM_RISK_VALUES,
  WORK_ITEM_SOURCE_VALUES,
  WORK_ITEM_URGENCY_VALUES,
} from "../../../../contract/work-item.js";
import { INTENT_TARGETS } from "../../../../contract/intent.js";
import { NAV_KEYS } from "../../../../contract/surface.js";
import type { ToolDescriptor } from "../../../../contract/bot-tool.js";
import type { SemanticCard } from "../../../../contract/semantic.js";

const objectSchema = { type: "object", additionalProperties: false } as const;
const stringArray = {
  type: "array",
  items: { type: "string" },
  maxItems: 64,
} as const;

export const BOT_TOOLS: readonly ToolDescriptor[] = [
  {
    schema_version: 1,
    id: "ui.navigate",
    title: "导航到 Cockpit 工作面",
    description:
      "切换到受控 Cockpit 页面；不接受任意 URL、selector 或 JavaScript。",
    inputSchema: {
      ...objectSchema,
      properties: { view: { type: "string", enum: NAV_KEYS } },
      required: ["view"],
    },
    effect: "navigate",
    authorization: "utterance",
    executor: { kind: "web", binding: "ui.navigate" },
    audiences: ["founder", "partner"],
    surfaces: ["surface.system.cockpit"],
    implementation_status: "verified",
    deployment_status: "not_deployed",
    semantic: {
      domain: "cockpit",
      aliases: ["带我去", "打开页面"],
      tags: ["navigation", "url"],
      exposure: "scoped",
      source_refs: ["web/src/actions/registry.ts", "contract/ui-action.ts"],
    },
  },
  {
    schema_version: 1,
    id: "ui.select-object",
    title: "选择资源对象",
    description:
      "打开当前裁剪快照中已存在的 Area、Goal、Project、Team 或 Infra 对象。",
    inputSchema: {
      ...objectSchema,
      properties: { object_ref: { type: "string", maxLength: 128 } },
      required: ["object_ref"],
    },
    effect: "navigate",
    authorization: "utterance",
    executor: { kind: "web", binding: "ui.select-object" },
    audiences: ["founder", "partner"],
    surfaces: ["surface.cockpit.map"],
    implementation_status: "verified",
    deployment_status: "not_deployed",
    semantic: {
      domain: "cockpit",
      aliases: ["打开对象", "选中"],
      tags: ["selection", "object"],
      exposure: "scoped",
      source_refs: [
        "web/src/actions/registry.ts",
        "web/src/resource-object.ts",
      ],
    },
  },
  {
    schema_version: 1,
    id: "ui.apply-filter",
    title: "应用页面筛选",
    description: "在当前页面的受控筛选字段和值闭集中更新视图状态。",
    inputSchema: {
      ...objectSchema,
      properties: {
        view: { type: "string", enum: NAV_KEYS },
        key: { type: "string", maxLength: 40 },
        value: { type: "string", maxLength: 80 },
      },
      required: ["view", "key", "value"],
    },
    effect: "read",
    authorization: "utterance",
    executor: { kind: "web", binding: "ui.apply-filter" },
    audiences: ["founder", "partner"],
    surfaces: ["surface.system.cockpit"],
    implementation_status: "verified",
    deployment_status: "not_deployed",
    semantic: {
      domain: "cockpit",
      aliases: ["筛选", "只看"],
      tags: ["filter", "read"],
      exposure: "scoped",
      source_refs: ["web/src/actions/registry.ts", "web/src/url.ts"],
    },
  },
  {
    schema_version: 1,
    id: "ui.reveal-evidence",
    title: "查看证据",
    description: "打开或复制当前裁剪快照已经提供的稳定证据引用。",
    inputSchema: {
      ...objectSchema,
      properties: {
        href: { type: "string", maxLength: 512 },
        label: { type: "string", maxLength: 120 },
      },
      required: ["href", "label"],
    },
    effect: "read",
    authorization: "utterance",
    executor: { kind: "web", binding: "ui.reveal-evidence" },
    audiences: ["founder", "partner"],
    surfaces: ["surface.system.cockpit"],
    implementation_status: "verified",
    deployment_status: "not_deployed",
    semantic: {
      domain: "cockpit",
      aliases: ["查看证据", "打开引用"],
      tags: ["evidence", "ref"],
      exposure: "scoped",
      source_refs: ["web/src/actions/registry.ts", "web/src/refs.ts"],
    },
  },
  {
    schema_version: 1,
    id: "context.read",
    title: "读取动态正文",
    description:
      "按稳定 Memory、runlog 或 Artifact 引用读取当前接收者有权看到的正文。",
    inputSchema: {
      ...objectSchema,
      properties: {
        refs: {
          type: "array",
          items: { type: "string" },
          minItems: 1,
          maxItems: 8,
        },
        byte_budget: { type: "integer", minimum: 1, maximum: 24000 },
      },
      required: ["refs"],
    },
    effect: "read",
    authorization: "authority",
    executor: { kind: "brain-mcp", tool: "context_read" },
    audiences: ["founder", "partner"],
    surfaces: [
      "surface.cockpit.workitem",
      "surface.cockpit.projects",
      "surface.cockpit.records",
    ],
    implementation_status: "verified",
    deployment_status: "not_deployed",
    semantic: {
      domain: "memory",
      aliases: ["正文读取", "展开上下文"],
      tags: ["memory", "artifact", "runlog"],
      exposure: "scoped",
      source_refs: [
        "panel/src/bot/tools/registry.ts",
        "brain-mcp/intent/serve/context_read.py",
      ],
    },
  },
  {
    schema_version: 1,
    id: "profile.ask",
    title: "咨询具名治理 Profile",
    description: "把需要 SOUL、记忆或领域判断的问题交给只读白名单 Profile。",
    inputSchema: {
      ...objectSchema,
      properties: {
        profile: { type: "string", enum: CONSULT_PROFILES },
        task: { type: "string", enum: CONSULT_TASKS },
        scope: {
          type: "object",
          additionalProperties: false,
          properties: {
            goal: { type: "string" },
            project: { type: "string" },
            infra: { type: "string" },
            since: { type: "string" },
          },
        },
        verbatim: { type: "string", maxLength: 2000 },
      },
      required: ["profile", "task"],
    },
    effect: "read",
    authorization: "authority",
    executor: { kind: "brain-mcp", tool: "profile_ask" },
    audiences: ["founder"],
    surfaces: ["surface.system.cockpit"],
    implementation_status: "verified",
    deployment_status: "unknown",
    semantic: {
      domain: "cockpit",
      aliases: ["深入咨询", "复盘", "开方"],
      tags: ["profile", "consult"],
      exposure: "private",
      source_refs: ["panel/src/bot/tools/registry.ts", "contract/consult.ts"],
    },
  },
  {
    schema_version: 1,
    id: "declaration.upsert",
    title: "创建或更新声明",
    description:
      "创建或更新 Area、Goal、Project、Team 或项目 Memory 的可写内容字段。",
    inputSchema: {
      ...objectSchema,
      properties: {
        target: { type: "string", enum: INTENT_TARGETS },
        slug: { type: "string", maxLength: 64 },
        title: { type: "string", maxLength: 200 },
        content: { type: "string", maxLength: 20000 },
        scope: { type: "string", enum: ["project", "resource", "role"] },
        category: { type: "string", maxLength: 40 },
        division: { type: "string", maxLength: 64 },
        area: { type: "string", maxLength: 64 },
        horizon: { type: "string", maxLength: 12 },
        success: stringArray,
        standard: { type: "string", maxLength: 300 },
        objects: stringArray,
        goals: stringArray,
      },
      required: ["target", "slug", "content"],
    },
    effect: "write",
    authorization: "preview",
    executor: {
      kind: "composite",
      binding: "declaration.upsert",
      tools: [
        "area_upsert",
        "goal_upsert",
        "project_upsert",
        "team_upsert",
        "memory_write",
      ],
    },
    audiences: ["founder"],
    surfaces: [
      "surface.cockpit.goals",
      "surface.cockpit.projects",
      "surface.cockpit.team",
    ],
    implementation_status: "implemented",
    deployment_status: "not_deployed",
    semantic: {
      domain: "cockpit",
      aliases: ["修改声明", "创建目标", "更新项目", "记住"],
      tags: ["intent", "write"],
      exposure: "private",
      source_refs: ["panel/src/intents.ts", "contract/intent.ts"],
    },
  },
  {
    schema_version: 1,
    id: "infra.manage",
    title: "管理基础设施声明",
    description:
      "把当前基础设施对象的显式管理请求交给 infra-manager，并由 Brain authority 裁决写入。",
    inputSchema: {
      ...objectSchema,
      properties: {
        infra_ref: { type: "string", maxLength: 128 },
        verbatim: { type: "string", maxLength: 2000 },
      },
      required: ["verbatim"],
    },
    effect: "write",
    authorization: "utterance",
    executor: { kind: "brain-mcp", tool: "profile_ask" },
    audiences: ["founder"],
    surfaces: ["surface.cockpit.infra"],
    implementation_status: "verified",
    deployment_status: "unknown",
    semantic: {
      domain: "infra",
      aliases: ["管理基建", "更新恢复声明"],
      tags: ["infra", "profile", "write"],
      exposure: "private",
      source_refs: ["panel/src/consult.ts", "contract/consult.ts"],
    },
  },
  {
    schema_version: 1,
    id: "workitem.create",
    title: "创建 WorkItem",
    description:
      "创建一个项目归属明确、带共享 Context、整体验收与 Role/Hand 执行约束的 WorkItem。",
    inputSchema: {
      ...objectSchema,
      properties: {
        title: { type: "string", maxLength: 160 },
        objective: { type: "string", maxLength: 8000 },
        project_ref: { type: "string", maxLength: 128 },
        goal_refs: stringArray,
        success_criteria: { ...stringArray, minItems: 1 },
        constraints: stringArray,
        labels: {
          type: "object",
          additionalProperties: false,
          properties: {
            kind: { type: "string", enum: WORK_ITEM_KIND_VALUES },
            intent: { type: "string", enum: WORK_ITEM_INTENT_VALUES },
            source: { type: "string", enum: WORK_ITEM_SOURCE_VALUES },
            impact: { type: "string", enum: WORK_ITEM_IMPACT_VALUES },
            urgency: { type: "string", enum: WORK_ITEM_URGENCY_VALUES },
            risk: { type: "string", enum: WORK_ITEM_RISK_VALUES },
            horizon: { type: "string", enum: WORK_ITEM_HORIZON_VALUES },
            tags: stringArray,
          },
          required: [
            "kind",
            "intent",
            "source",
            "impact",
            "urgency",
            "risk",
            "horizon",
            "tags",
          ],
        },
        execution_policy: {
          type: "object",
          additionalProperties: false,
          properties: {
            coordinator_role_ref: { type: ["string", "null"], maxLength: 320 },
            required_role_refs: stringArray,
            allowed_role_refs: stringArray,
            preferred_hand_refs: stringArray,
            allowed_hand_refs: stringArray,
            workflow_ref: { type: ["string", "null"], maxLength: 160 },
          },
          required: [
            "coordinator_role_ref",
            "required_role_refs",
            "allowed_role_refs",
            "preferred_hand_refs",
            "allowed_hand_refs",
            "workflow_ref",
          ],
        },
      },
      required: [
        "title",
        "objective",
        "project_ref",
        "goal_refs",
        "success_criteria",
        "constraints",
        "labels",
        "execution_policy",
      ],
    },
    effect: "write",
    authorization: "preview",
    executor: {
      kind: "composite",
      binding: "workitem.create",
      tools: ["workitem_create"],
    },
    audiences: ["founder"],
    surfaces: ["surface.cockpit.runs", "surface.cockpit.workitem"],
    implementation_status: "implemented",
    deployment_status: "not_deployed",
    semantic: {
      domain: "task",
      aliases: ["创建工作项", "建立业务改变"],
      tags: ["work-item", "context", "hermes"],
      exposure: "private",
      source_refs: ["panel/src/work-items.ts", "contract/work-item.ts"],
    },
  },
] as const;

export function semanticCardsForTools(
  tools: readonly ToolDescriptor[] = BOT_TOOLS,
): SemanticCard[] {
  return tools.map((tool) => ({
    schema_version: 1,
    id: `action.${tool.id}`,
    kind: "action",
    title: tool.title,
    summary: tool.description,
    domain: tool.semantic.domain,
    aliases: tool.semantic.aliases,
    tags: tool.semantic.tags,
    implementation_status: tool.implementation_status,
    deployment_status: tool.deployment_status,
    audiences: tool.audiences,
    exposure: tool.semantic.exposure,
    source_refs: tool.semantic.source_refs,
    relations: tool.surfaces.length ? { runs_on: tool.surfaces } : undefined,
    last_reconciled: "2026-07-29",
    effect:
      tool.effect === "navigate"
        ? "navigate"
        : tool.effect === "read"
          ? "read"
          : tool.effect === "write"
            ? "write"
            : "execute",
  }));
}

export function toolsForAudience(
  audience: "founder" | "partner",
): readonly ToolDescriptor[] {
  return BOT_TOOLS.filter((tool) => tool.audiences.includes(audience));
}
