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
    summary: "打开当前页面资源中已存在的 Area、Goal、Project、Team 或 Infra 对象。",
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
    summary: "打开或复制当前页面查询已经提供的稳定证据引用。",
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
    id: "resource.read",
    title: "读取 Authority 正文",
    summary: "按稳定 ref 从所属 Authority Resource 读取当前接收者有权看到的正文。",
    effect: "read",
    audiences: ["founder", "partner"],
    implementation_status: "verified",
    deployment_status: "not_deployed",
    semantic: {
      domain: "memory",
      aliases: ["正文读取", "展开上下文"],
      tags: ["resource", "memory", "artifact", "project"],
      exposure: "scoped",
      source_refs: ["oc_app/capabilities/project/role.py", "oc_app/capabilities/work/role.py"],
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
    id: "task.create",
    title: "创建项目 Task",
    summary: "在一个既有 Project 的 Kanboard 权威板上创建 Task，并可声明 DAG 依赖与自动 Hand 选择器。",
    effect: "write",
    audiences: ["founder"],
    implementation_status: "verified",
    deployment_status: "deployed",
    semantic: {
      domain: "task",
      aliases: ["创建任务", "加入项目看板"],
      tags: ["task", "kanboard", "dag"],
      exposure: "private",
      source_refs: ["web/src/components/project/ProjectTasksTab.tsx", "oc_app/capabilities/work/role.py"],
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
      source_refs: ["oc_app/capabilities/memory/role.py", "one-creator/docs/design/30-interfaces/cockpit.md"],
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
      source_refs: ["oc_app/capabilities/notebook/role.py", "one-creator/docs/design/30-interfaces/cockpit.md"],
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
