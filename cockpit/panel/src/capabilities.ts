/**
 * The L0 capability registry, the single declaration of what atomic
 * capabilities the cockpit has.
 *
 * Its predecessor was an 830-line function-calling tool table for an LLM:
 * every entry carried a JSON Schema input shape, an executor route, and
 * authorization semantics, compiled into a manifest per turn by the local
 * orchestrator. That orchestrator was retired, and all three of those went
 * with it — the cockpit no longer runs any function-calling loop.
 *
 * What's left is pure declaration: which capabilities the cockpit has,
 * whether each is read or write, who can see it, and how it describes
 * itself. Two consumers, neither related to an LLM: the action-plane
 * exit-contract assertion (an action's commits must be existing L0 write
 * capabilities), and the semantic catalog's action cards (the system's own
 * self-description, read by people and by a backend agent).
 *
 * Why this layer is kept rather than removed along with the orchestrator:
 * the earlier decision only rejected the cockpit choosing its own tools and
 * running its own loop, not the cockpit knowing what capabilities it has.
 * L0 is still the base of the three-layer action-plane model, and
 * permission auditing happens only at L0 — actions can grow to fifty
 * without growing the attack surface, precisely because they can only ever
 * pick from this table. Removing it would leave the exit contract's rule
 * that an action with no landing effect must not exist with nothing to
 * assert against.
 *
 * This table no longer enters any model's context at all. It is a
 * build-time constant, read only by the two consumers above. Adding an
 * entry declares that the cockpit gained a capability, not that some model
 * gained a tool.
 */

import type {
  SemanticAudience,
  SemanticCard,
  SemanticDomain,
  SemanticExposure,
} from "../../contract/semantic.js";

/** A capability's effect type. write is the only kind that may serve as
 an L1 exit point. */
export type CapabilityEffect = "read" | "navigate" | "write" | "execute";

export interface CapabilityDescriptor {
  id: string;
  title: string;
  summary: string;
  effect: CapabilityEffect;
  audiences: SemanticAudience[];
  implementation_status: "implemented" | "verified";
  deployment_status: "not_deployed" | "partial" | "deployed" | "unknown";
  semantic: {
    domain: SemanticDomain;
    aliases: string[];
    tags: string[];
    exposure: SemanticExposure;
    source_refs: string[];
  };
}

export const L0_CAPABILITIES: readonly CapabilityDescriptor[] = [
  {
    id: "ui.navigate",
    title: "导航到 Cockpit 工作面",
    summary: "切换到受控 Cockpit 页面；不接受任意 URL、selector 或 JavaScript。",
    effect: "navigate",
    audiences: ["founder", "partner"],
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
    id: "ui.select-object",
    title: "选择资源对象",
    summary: "打开当前裁剪快照中已存在的 Area、Goal、Project、Team 或 Infra 对象。",
    effect: "navigate",
    audiences: ["founder", "partner"],
    implementation_status: "verified",
    deployment_status: "not_deployed",
    semantic: {
      domain: "cockpit",
      aliases: ["打开对象", "选中"],
      tags: ["selection", "object"],
      exposure: "scoped",
      source_refs: ["web/src/actions/registry.ts", "web/src/resource-object.ts"],
    },
  },
  {
    id: "ui.apply-filter",
    title: "应用页面筛选",
    summary: "在当前页面的受控筛选闭集中更新视图状态。各页可用筛选与取值:\nhome: act=all|decide|know|noise · f=all|decision|digest|workflow|infra|cost · mode=list|queue\nruns: st=blocked|working|queued|done|ended|unknown · hold=human|system · bv=list|board · hist=1 · proj=<按项目筛回执(~none = 无项目)>\nprojects: dim=area|category|division|substrate|exposure · group=<只看某个分组> · q=<关键词搜索>\nteam: lens=roster|catalog|matrix|health · division=<只看某个 division> · q=<关键词搜索>\ninfra: axis=bucket|layer|gap · bucket=<只看某个 bucket> · q=<关键词搜索>\ngoals: area=<只看某个领域下的目标>",
    effect: "read",
    audiences: ["founder", "partner"],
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
    id: "ui.reveal-evidence",
    title: "查看证据",
    summary: "打开或复制当前裁剪快照已经提供的稳定证据引用。",
    effect: "read",
    audiences: ["founder", "partner"],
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
    id: "context.read",
    title: "读取动态正文",
    summary: "按稳定 Memory、runlog 或 Artifact 引用读取当前接收者有权看到的正文。",
    effect: "read",
    audiences: ["founder", "partner"],
    implementation_status: "verified",
    deployment_status: "not_deployed",
    semantic: {
      domain: "memory",
      aliases: ["正文读取", "展开上下文"],
      tags: ["memory", "artifact", "runlog"],
      exposure: "scoped",
      source_refs: ["panel/src/bot/tools/registry.ts", "brain-mcp/app/context_read.py"],
    },
  },
  {
    id: "profile.ask",
    title: "咨询具名治理 Profile",
    summary: "把需要 SOUL、记忆或领域判断的问题交给只读白名单 Profile。",
    effect: "read",
    audiences: ["founder"],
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
    id: "declaration.upsert",
    title: "创建或更新声明",
    summary: "创建或更新 Area、Goal、Project、Team 或项目 Memory 的可写内容字段。",
    effect: "write",
    audiences: ["founder"],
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
    id: "infra.manage",
    title: "管理基础设施声明",
    summary: "把当前基础设施对象的显式管理请求交给 infra-manager，并由 Brain authority 裁决写入。",
    effect: "write",
    audiences: ["founder"],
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
    id: "workitem.create",
    title: "创建 WorkItem",
    summary: "创建一个项目归属明确、带共享 Context、整体验收与 Role/Hand 执行约束的 WorkItem。",
    effect: "write",
    audiences: ["founder"],
    implementation_status: "implemented",
    deployment_status: "not_deployed",
    semantic: {
      domain: "task",
      aliases: ["创建工作项", "建立业务改变"],
      tags: ["work-item", "context", "backlog"],
      exposure: "private",
      source_refs: ["panel/src/work-items.ts", "contract/work-item.ts"],
    },
  },
  {
    id: "board.comment",
    title: "评论 Card",
    summary: "向当前可见的 Backlog Card 追加一条评论，不改变执行状态。",
    effect: "write",
    audiences: ["founder"],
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
    id: "board.complete",
    title: "完成 Card",
    summary: "用当前 run-id/lease 守卫完成一张 Backlog Card；陈旧 run 会被拒绝且不会自动重试。",
    effect: "write",
    audiences: ["founder"],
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
    id: "board.block",
    title: "阻塞 Card",
    summary: "用当前 run-id/lease 守卫阻塞一张 Backlog Card；陈旧 run 会被拒绝且不会自动重试。",
    effect: "write",
    audiences: ["founder"],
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
    id: "board.cancel",
    title: "取消 Card",
    summary: "归档一张 Backlog Card 并关闭当前 run，使迟到写入被 lease 守卫拒绝。",
    effect: "write",
    audiences: ["founder"],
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
  {
    id: "board.unblock",
    title: "放行 Card",
    summary: "放行一张 blocked 的 Backlog Card，使其 DAG 能继续推进。这是「等你 YES」队列里每一条对应的动作。放行后由依赖决定进 ready 还是继续等父卡——不保证按完立刻有手接。",
    effect: "write",
    audiences: ["founder"],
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
    id: "board.respond",
    title: "回答待人项",
    summary: "回答一条 HITL 待人项：permission 类选一个 ACP option，input 类给一段文本。**与 `/next` 是同一个入口**（brain 的 `work_respond`）——真相源只有一个（Storage Work Unit 的 Backlog Card 与评论），交互触发点有两个（各种手 / 座舱）。答复先落 Card comment 再解阻；live run 还在就顺带 respond 回去让它接着跑，不在就靠卡上下文冷恢复。**执行体无关**：Hermes ACP 与 CC/Codex 手提的待人项形状相同。",
    effect: "write",
    audiences: ["founder"],
    implementation_status: "implemented",
    deployment_status: "not_deployed",
    semantic: {
      domain: "task",
      aliases: ["回答", "批准", "放行请求", "回复 agent", "HITL"],
      tags: ["board", "card", "hitl", "acp", "decision-queue"],
      exposure: "private",
      source_refs: ["contract/board.ts", "brain-mcp/domains/execution/pending.py"],
    },
  },
  {
    id: "board.reassign",
    title: "改指派",
    summary: "把一张 Backlog Card 交给另一个 role/hand。**running 卡会被拒**——在飞的手仍持着那个 lease/run，改 assignee 只改标签不改所有权。要换人先取消或等它停。",
    effect: "write",
    audiences: ["founder"],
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
  // card-level priority was removed entirely as of this writing
  {
    id: "recall.notebook",
    title: "检索个人笔记",
    summary: "按关键词或路径检索个人笔记(Obsidian vault)并返回片段;只读,不修改任何笔记。",
    effect: "read",
    audiences: ["founder"],
    implementation_status: "implemented",
    deployment_status: "unknown",
    semantic: {
      domain: "memory",
      aliases: ["查笔记", "我之前的结论", "以前想明白的"],
      tags: ["notebook", "recall", "memory"],
      exposure: "private",
      source_refs: ["brain-mcp/app/recall_api.py", "one-creator/docs/design/action-plane.md"],
    },
  },
  {
    id: "notebook.capture",
    title: "写入笔记收件箱",
    summary: "把一条杂思、结论或 idea 追加到个人笔记收件箱;只新建文件、从不覆写既有笔记。",
    effect: "write",
    audiences: ["founder", "partner"],
    implementation_status: "implemented",
    deployment_status: "not_deployed",
    semantic: {
      domain: "memory",
      aliases: ["记一笔", "记录杂思", "存下来", "上浮结论"],
      tags: ["notebook", "capture", "inbox", "append-only"],
      exposure: "private",
      source_refs: ["brain-mcp/domains/notebook/notebook_tools.py", "one-creator/docs/design/action-plane.md"],
    },
  },
] as const;

/** The two id sets the exit contract needs, asserted against at module load time. */
export const CAPABILITY_IDS: ReadonlySet<string> = new Set(
  L0_CAPABILITIES.map((cap) => cap.id),
);
export const WRITE_CAPABILITY_IDS: ReadonlySet<string> = new Set(
  L0_CAPABILITIES.filter((cap) => cap.effect === "write").map((cap) => cap.id),
);

/**
 * The action card in the semantic catalog, the system's own
 * self-description of what it can do.
 *
 * Read by people and a backend agent, never a local model — there is no
 * local model anymore.
 */
export function capabilitySemanticCards(
  capabilities: readonly CapabilityDescriptor[] = L0_CAPABILITIES,
): SemanticCard[] {
  return capabilities.map((cap) => ({
    schema_version: 1,
    id: `action.${cap.id}`,
    kind: "action",
    title: cap.title,
    summary: cap.summary,
    domain: cap.semantic.domain,
    aliases: cap.semantic.aliases,
    tags: cap.semantic.tags,
    implementation_status: cap.implementation_status,
    deployment_status: cap.deployment_status,
    audiences: cap.audiences,
    exposure: cap.semantic.exposure,
    source_refs: cap.semantic.source_refs,
    last_reconciled: "2026-08-03",
    effect: cap.effect,
  }));
}

export function capabilitiesForAudience(
  audience: SemanticAudience,
): readonly CapabilityDescriptor[] {
  return L0_CAPABILITIES.filter((cap) => cap.audiences.includes(audience));
}
