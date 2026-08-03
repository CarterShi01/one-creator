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
import { NOTE_KINDS } from "../../../../contract/notebook.js";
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
  {
    schema_version: 1,
    id: "board.comment",
    title: "评论 Card",
    description: "向当前可见的 Hermes Card 追加一条评论，不改变执行状态。",
    inputSchema: {
      ...objectSchema,
      properties: {
        board: { type: "string", maxLength: 128 },
        task_id: { type: "string", maxLength: 128 },
        body: { type: "string", minLength: 1, maxLength: 8000 },
      },
      required: ["board", "task_id", "body"],
    },
    effect: "write",
    authorization: "preview",
    executor: { kind: "brain-mcp", tool: "kanban_comment" },
    audiences: ["founder"],
    surfaces: ["surface.cockpit.run", "surface.cockpit.workitem"],
    implementation_status: "implemented",
    deployment_status: "not_deployed",
    semantic: {
      domain: "task",
      aliases: ["评论卡", "补充执行说明"],
      tags: ["board", "card", "comment"],
      exposure: "private",
      source_refs: ["panel/src/bot/router.ts", "contract/board.ts"],
    },
  },
  {
    schema_version: 1,
    id: "board.complete",
    title: "完成 Card",
    description: "用当前 run-id 守卫完成一张 Hermes Card；陈旧 run 会被拒绝且不会自动重试。",
    inputSchema: {
      ...objectSchema,
      properties: {
        board: { type: "string", maxLength: 128 },
        task_id: { type: "string", maxLength: 128 },
        result: { type: "string", minLength: 1, maxLength: 16000 },
        summary: { type: "string", maxLength: 2000 },
        expected_run_id: { type: "integer", minimum: 1 },
      },
      required: ["board", "task_id", "result", "expected_run_id"],
    },
    effect: "write",
    authorization: "preview",
    executor: { kind: "brain-mcp", tool: "kanban_complete" },
    audiences: ["founder"],
    surfaces: ["surface.cockpit.run", "surface.cockpit.workitem"],
    implementation_status: "implemented",
    deployment_status: "not_deployed",
    semantic: {
      domain: "task",
      aliases: ["完成卡", "收卡"],
      tags: ["board", "card", "complete", "run-id"],
      exposure: "private",
      source_refs: ["panel/src/bot/router.ts", "contract/board.ts"],
    },
  },
  {
    schema_version: 1,
    id: "board.block",
    title: "阻塞 Card",
    description: "用当前 run-id 守卫阻塞一张 Hermes Card；陈旧 run 会被拒绝且不会自动重试。",
    inputSchema: {
      ...objectSchema,
      properties: {
        board: { type: "string", maxLength: 128 },
        task_id: { type: "string", maxLength: 128 },
        reason: { type: "string", minLength: 1, maxLength: 4000 },
        expected_run_id: { type: "integer", minimum: 1 },
      },
      required: ["board", "task_id", "reason", "expected_run_id"],
    },
    effect: "write",
    authorization: "preview",
    executor: { kind: "brain-mcp", tool: "kanban_block" },
    audiences: ["founder"],
    surfaces: ["surface.cockpit.run", "surface.cockpit.workitem"],
    implementation_status: "implemented",
    deployment_status: "not_deployed",
    semantic: {
      domain: "task",
      aliases: ["阻塞卡", "暂停执行"],
      tags: ["board", "card", "block", "run-id"],
      exposure: "private",
      source_refs: ["panel/src/bot/router.ts", "contract/board.ts"],
    },
  },
  {
    schema_version: 1,
    id: "board.cancel",
    title: "取消 Card",
    description: "归档一张 Hermes Card 并关闭当前 run，使迟到写入被原生守卫拒绝。",
    inputSchema: {
      ...objectSchema,
      properties: {
        board: { type: "string", maxLength: 128 },
        task_id: { type: "string", maxLength: 128 },
      },
      required: ["board", "task_id"],
    },
    effect: "write",
    authorization: "preview",
    executor: { kind: "brain-mcp", tool: "kanban_cancel" },
    audiences: ["founder"],
    surfaces: ["surface.cockpit.run", "surface.cockpit.workitem"],
    implementation_status: "implemented",
    deployment_status: "not_deployed",
    semantic: {
      domain: "task",
      aliases: ["取消卡", "归档卡"],
      tags: ["board", "card", "cancel"],
      exposure: "private",
      source_refs: ["panel/src/bot/router.ts", "contract/board.ts"],
    },
  },
  // ── 放行三动作(2026-08-03,补 ADR 0083 §3 的误记)────────────────────────────
  //
  // 0083 把这三件记作「Brain 侧当前确实没有对应工具」→ 不放行。那是**功能缺口被误记成
  // 安全裁决**:`kb.unblock_task` 一直都在。按 ADR 0071「属功能限制 → 删掉」补上。
  // 与 claim/sweep/改依赖边的区别很清楚:那三件是**逐条判过**不放行的,这三件不是。
  //
  // ★ `expected_run_id` 在这三个上**不是 required**,与 Brain 签名一致 —— 不是放松守卫:
  //   complete/block 必然作用在一张在跑的卡上,故必有 run;而 blocked 卡可能从未跑过
  //   (`gate: human` 的人闸卡),要求它会让这类卡永远解不开。
  //   Brain 的 `_guard_card` 另有状态守卫兜底(unblock 还额外要求「仍是 blocked」)。
  {
    schema_version: 1,
    id: "board.unblock",
    title: "放行 Card",
    description:
      "放行一张 blocked 的 Hermes Card，使其 DAG 能继续推进。这是「等你 YES」队列里每一条对应的动作。"
      + "放行后由依赖决定进 ready 还是继续等父卡——不保证按完立刻有手接。",
    inputSchema: {
      ...objectSchema,
      properties: {
        board: { type: "string", maxLength: 128 },
        task_id: { type: "string", maxLength: 128 },
        reason: { type: "string", minLength: 1, maxLength: 4000 },
        expected_run_id: { type: "integer", minimum: 1 },
      },
      required: ["board", "task_id"],
    },
    effect: "write",
    authorization: "preview",
    executor: { kind: "brain-mcp", tool: "kanban_unblock" },
    audiences: ["founder"],
    surfaces: ["surface.cockpit.run", "surface.cockpit.workitem", "surface.cockpit.home"],
    implementation_status: "implemented",
    deployment_status: "not_deployed",
    semantic: {
      domain: "task",
      aliases: ["解除阻塞", "放行", "解阻", "批准继续"],
      tags: ["board", "card", "unblock", "decision-queue"],
      exposure: "private",
      source_refs: ["panel/src/bot/router.ts", "contract/board.ts"],
    },
  },
  {
    schema_version: 1,
    id: "board.reassign",
    title: "改指派",
    description:
      "把一张 Hermes Card 交给另一个 role/hand。**running 卡会被拒**——在飞的手仍持着那个 run，"
      + "改 assignee 只改标签不改所有权。要换人先取消或等它停。",
    inputSchema: {
      ...objectSchema,
      properties: {
        board: { type: "string", maxLength: 128 },
        task_id: { type: "string", maxLength: 128 },
        assignee: { type: "string", minLength: 1, maxLength: 200 },
        expected_run_id: { type: "integer", minimum: 1 },
      },
      required: ["board", "task_id", "assignee"],
    },
    effect: "write",
    authorization: "preview",
    executor: { kind: "brain-mcp", tool: "kanban_reassign" },
    audiences: ["founder"],
    surfaces: ["surface.cockpit.run", "surface.cockpit.workitem"],
    implementation_status: "implemented",
    deployment_status: "not_deployed",
    semantic: {
      domain: "task",
      aliases: ["改指派", "换人", "转派"],
      tags: ["board", "card", "reassign"],
      exposure: "private",
      source_refs: ["panel/src/bot/router.ts", "contract/board.ts"],
    },
  },
  {
    schema_version: 1,
    id: "board.priority",
    title: "改优先级",
    description:
      "给一张 Hermes Card 重新定级：1=最高 … 5=最低，0=未定级。"
      + "**超出范围直接拒绝而不夹紧**——静默改成 5 会让人以为设了最高优先级。",
    inputSchema: {
      ...objectSchema,
      properties: {
        board: { type: "string", maxLength: 128 },
        task_id: { type: "string", maxLength: 128 },
        priority: { type: "integer", minimum: 0, maximum: 5 },
        expected_run_id: { type: "integer", minimum: 1 },
      },
      required: ["board", "task_id", "priority"],
    },
    effect: "write",
    authorization: "preview",
    executor: { kind: "brain-mcp", tool: "kanban_priority" },
    audiences: ["founder"],
    surfaces: ["surface.cockpit.run", "surface.cockpit.workitem"],
    implementation_status: "implemented",
    deployment_status: "not_deployed",
    semantic: {
      domain: "task",
      aliases: ["改优先级", "提优先级", "定级"],
      tags: ["board", "card", "priority"],
      exposure: "private",
      source_refs: ["panel/src/bot/router.ts", "contract/board.ts"],
    },
  },
  // ── Notebook 三接点 · ① 读(action-plane §8.2)────────────────────────────
  //
  // cockpit **渲染的是答案,不是 vault**。这正是「上下文编译器」该干的事:无界正文在私域
  // 被裁成一段恰好够判断的话。也顺手回避了"cockpit 没有 markdown 渲染器" —— 它本来就不该渲染。
  //
  // ⚠️ **founder-only,且以 ADR 0082 复核为前置**:notebook 正文无中介地进 agent 提示词
  // (且 Space Lua 可执行)= 私域不可控面。工具结果必须当**不可信数据**处理,不是指令。
  {
    schema_version: 1,
    id: "recall.notebook",
    title: "检索个人笔记",
    description:
      "按关键词或路径检索个人笔记(Obsidian vault)并返回片段;只读,不修改任何笔记。",
    inputSchema: {
      ...objectSchema,
      properties: {
        query: { type: "string", maxLength: 200 },
        path: { type: "string", maxLength: 300 },
      },
    },
    effect: "read",
    authorization: "utterance",
    executor: { kind: "brain-mcp", tool: "recall_notebook" },
    // partner 不给:notebook 里有 growth/ 个人感悟与跨项目结论(action-plane §7.2)。
    // 「写出去可以回收,读出去回不来」——与 intent 契约里 exposure 单向门同理。
    audiences: ["founder"],
    surfaces: ["surface.system.cockpit"],
    implementation_status: "implemented",
    deployment_status: "unknown",
    semantic: {
      domain: "memory",
      aliases: ["查笔记", "我之前的结论", "以前想明白的"],
      tags: ["notebook", "recall", "memory"],
      exposure: "private",
      source_refs: [
        "brain-mcp/intent/serve/recall_api.py",
        "one-creator/docs/design/action-plane.md",
      ],
    },
  },
  // ── Notebook 三接点 · ② 写(action-plane §4.1 / §4.4)──────────────────────
  //
  // 一把工具,三种 note_kind:
  //   fleeting —— 记录杂思。零摩擦,不走三段引导,输入即落盘。
  //   deposit  —— 上浮结论。**必须**带 provenance(receipt/workitem),人改+确认。
  //   idea     —— idea 论证不通过时的存档。"论证不通过"是一等出口,不是失败。
  //
  // 安全走**落点隔离**,不走确认门(杂思按定义就是自由文本,两段式确认会杀死它):
  //   · append-only 新文件,永不覆写;文件名由**服务端**从时间戳生成,绝不接受用户输入
  //     → 直接消灭 `contract/intent.ts` 注释里记录的那整类 `../../` 路径穿越
  //   · 落 `notebook/inbox/`,**不在任何 agent 的自动读取面里** → 注入回路在这里物理断开
  //   · partner 落 `inbox/partner/<user>/` 且强制署名(§7.2:写全开、读限 scope)
  {
    schema_version: 1,
    id: "notebook.capture",
    title: "写入笔记收件箱",
    description:
      "把一条杂思、结论或 idea 追加到个人笔记收件箱;只新建文件、从不覆写既有笔记。",
    inputSchema: {
      ...objectSchema,
      properties: {
        note_kind: { type: "string", enum: NOTE_KINDS },
        body: { type: "string", minLength: 1, maxLength: 20000 },
        title: { type: "string", maxLength: 200 },
        // provenance:deposit 必填。白捡的 view+selection 由 panel 补,不由模型编。
        source_ref: { type: "string", maxLength: 256 },
      },
      required: ["note_kind", "body"],
    },
    effect: "write",
    // 模型发起时要人确认;人在行动面直提(`direct_commit`)时不经这条路 —— 那本来就是人在决定。
    authorization: "preview",
    executor: { kind: "brain-mcp", tool: "notebook_capture" },
    audiences: ["founder", "partner"],
    surfaces: ["surface.system.cockpit"],
    implementation_status: "implemented",
    deployment_status: "not_deployed",
    semantic: {
      domain: "memory",
      aliases: ["记一笔", "记录杂思", "存下来", "上浮结论"],
      tags: ["notebook", "capture", "inbox", "append-only"],
      exposure: "private",
      source_refs: [
        "brain-mcp/native/notebook/notebook_tools.py",
        "one-creator/docs/design/action-plane.md",
      ],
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
