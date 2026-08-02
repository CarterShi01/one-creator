/**
 * 行动面(Action Plane)契约 —— 权威设计见 `one-creator/docs/design/action-plane.md`。
 *
 * ⚠️ **不要裸用 `Action` 命名**(设计文档 §2):这套契约里 `action` 已被占三处 ——
 * `UiActionCall`(浏览器效果)、`MessageAction`(消息上的放行按钮)、`semantic.kind: "action"`
 * (语义目录里的系统动作卡)。展示名叫「行动 / Action」,标识符一律 `act` / `ActionFlow`。
 *
 * ## 三层模型(设计文档 §3)
 *
 * ```text
 * L2  会话 Session      长周期容器 · 可挂靠对象 · 有历史        → session.ts
 * L1  行动 ActionFlow   引导流程 = prompt + skill + 编排        → 本文件
 * L0  工具 Tool         原子能力,**权限只在这一层**            → bot-tool.ts
 * ```
 *
 * 每一层只是下一层的编排。三条推论:
 *
 * 1. 「记录杂思」不是一种写,它是 `notebook.capture`(L0)最薄的一层包装;
 *    `note_kind` 是**工具的参数**,不是行动的属性。
 * 2. 一个 session 里可以跑多个 ActionFlow —— 行动不是会话的类型,是会话里的一次调用。
 * 3. **权限审计只在 L0 做。** 行动长到 50 个,攻击面也不涨一分 —— 它们只能从 L0 工具里挑。
 *
 * ## 三条铁律(设计文档 §3.1)
 *
 * ① **出口契约:没有落点的行动不许存在。** 落成可机检断言 = `commits` 非空,或 `advisory: true`;
 *    二者皆无 → `assertActionFlows()` 在构建期报错。防的是"聊爽了关掉,系统里什么都没发生"。
 * ② **canvas 是「未落盘的提案」,不是编辑器。** 一旦 commit,正文归属转移到私域,cockpit 不再持有。
 * ③ **不因为多了入口就多一套写权限。** 行动是新入口,不是新权限 —— 故 `tools` 只能引用既有 L0 工具 id。
 */

import type { NavKey } from "./surface.js";
import type { SemanticAudience, SemanticDomain } from "./semantic.js";

/**
 * 一次行动在哪个运行时跑。**显式声明,不靠模型猜**(设计文档 §5.7)——
 * 「本地答还是转后台」做不好体验就崩:该转没转 → 答得浅;不该转硬转 → 干等 40 秒。
 *
 * · `panel`  —— 这一屏之内答完,秒级。不需要"记住"的都归这里。
 * · `hermes` —— 需要多轮 + 记忆 + 技能,十秒到分钟级,经 brain-mcp 中继到 Gateway `/v1/runs`。
 */
export const ACTION_RUNTIMES = ["panel", "hermes"] as const;
export type ActionRuntime = (typeof ACTION_RUNTIMES)[number];

export interface ActionFlowDescriptor {
  schema_version: 1;
  /** 稳定标识,形如 `notebook.capture` / `project.create` / `idea.appraise`。 */
  id: string;
  label: string;
  /** 复用既有九域,**不发明新分类**。 */
  domain: SemanticDomain;
  /** 在哪些视图置顶。复用 panel 编译 manifest 时已有的"按当前视图收窄"机制。 */
  affinity: NavKey[];
  /** 一句话:什么时候用它。同时是给 LLM 的选择依据,所以要写得像人话。 */
  when: string;
  runtime: ActionRuntime;
  /** 编排哪些 L0 工具(读 + 写都在这)。必须是 `BOT_TOOLS` 里已存在的 id。 */
  tools: readonly string[];
  /** `tools` 里 `effect: "write"` 的子集 = 这次行动的出口。 */
  commits: readonly string[];
  /** `commits` 为空时**必须**显式声明(纯引导/解释型),否则构建期报错。 */
  advisory?: true;
  /** 谁看得见。partner 只拿到 `partner` 子集(设计文档 §7.1)。 */
  audiences: readonly SemanticAudience[];
  /**
   * 零摩擦直提:跳过「① 澄清 → ② 草稿 → ③ 确认」三段,输入即 commit。
   * 只给「记录杂思」这类**不需要引导**的行动 —— 摩擦决定 capture 会不会被用(设计文档 §4.1)。
   */
  direct_commit?: true;
}

/**
 * 构建期不变量。三条都对应设计文档里一条铁律,漏了会在运行时变成"看起来能用但什么都没发生"。
 *
 * 放在契约层而不是 panel,是因为 web 与 panel 都读这张表 —— 谁先加载谁先发现。
 */
export function assertActionFlows(
  flows: readonly ActionFlowDescriptor[],
  knownToolIds: ReadonlySet<string>,
  writeToolIds: ReadonlySet<string>,
): void {
  const seen = new Set<string>();
  for (const flow of flows) {
    if (seen.has(flow.id)) throw new Error(`ActionFlow id 重复:${flow.id}`);
    seen.add(flow.id);

    // ① 出口契约
    if (flow.commits.length === 0 && flow.advisory !== true) {
      throw new Error(
        `ActionFlow ${flow.id} 既没有 commits 也没声明 advisory —— ` +
          "没有落点的行动不许存在(action-plane §3.1①)",
      );
    }
    if (flow.commits.length > 0 && flow.advisory === true) {
      throw new Error(`ActionFlow ${flow.id} 同时有 commits 与 advisory,语义矛盾`);
    }

    // ③ 不新增写权限:出口必须是既有 L0 写工具,行动不能凭空发明一条写路
    for (const tool of flow.tools) {
      if (!knownToolIds.has(tool)) {
        throw new Error(`ActionFlow ${flow.id} 引用了不存在的 L0 工具:${tool}`);
      }
    }
    for (const tool of flow.commits) {
      if (!flow.tools.includes(tool)) {
        throw new Error(`ActionFlow ${flow.id} 的 commits 必须是 tools 的子集:${tool}`);
      }
      if (!writeToolIds.has(tool)) {
        throw new Error(
          `ActionFlow ${flow.id} 把只读工具 ${tool} 当出口 —— ` +
            "出口只能是 effect:\"write\" 的 L0 工具(action-plane §3.1③)",
        );
      }
    }

    // 零摩擦直提只对单出口成立:多出口意味着要选,选就是引导,引导就不是零摩擦
    if (flow.direct_commit && flow.commits.length !== 1) {
      throw new Error(`ActionFlow ${flow.id} 声明了 direct_commit,但出口不唯一`);
    }
  }
}

/** 按 principal 与当前视图排序 —— 亲和视图置顶,其余按 id 稳定排序(设计文档 §3.4①)。 */
export function rankActionFlows(
  flows: readonly ActionFlowDescriptor[],
  audience: SemanticAudience,
  view: NavKey | null,
): ActionFlowDescriptor[] {
  return flows
    .filter((flow) => flow.audiences.includes(audience))
    .map((flow) => ({
      flow,
      score: view && flow.affinity.includes(view) ? 1 : 0,
    }))
    .sort((l, r) => r.score - l.score || l.flow.id.localeCompare(r.flow.id))
    .map((item) => item.flow);
}

/** 一次行动运行的公开形状。状态机**复用 `BotRunView`**,这里只记"哪次运行属于哪个行动"。 */
export interface ActionFlowRunRef {
  flow_id: string;
  run_id: string;
  runtime: ActionRuntime;
}

/**
 * ## 行动目录(构建期静态闭集)
 *
 * 放在契约层而不是 panel,有两个理由:
 * 1. **web 与 panel 都要读它** —— panel 负责按 principal 过滤后下发,web 在离线开发时直接读;
 *    两处各抄一份必然漂移,而漂移的表现是"线上有这个按钮、离线没有",最难查。
 * 2. 它就是**共享词汇**,和 `INTENT_TARGETS` / `NAV_KEYS` 同性质。
 *
 * ⚠️ **不可运行时增删改。** 参照物是 cron:那边的 `prompt` 是自由文本,而行动面是
 * 完全同构的问题 —— 每个行动背后同样是一段 prompt + skill。能运行时注册行动 =
 * 任意 prompt 注入面。校验在 panel(`actions/registry.ts`),因为只有那里能看到 L0 工具表。
 *
 * 📌 cron 的写面已经开给 founder 座舱(`CRON_INTENTS`,自由 prompt),那是一个**知情取舍**,
 * 靠"永不进 Bot 面 + 只 founder 座舱"兜。**别拿它当先例**给这里松绑:cron 的表单背后是人在
 * 逐个填,而行动目录是给 Bot 挑的 —— 让 LLM 能注册行动,才是真正的自复制注入面。
 */
export const ACTION_FLOW_CATALOG: readonly ActionFlowDescriptor[] = [
  // ── 记录杂思 ────────────────────────────────────────────────────────────
  //
  // **零摩擦是硬要求**,否则 capture 必死:不要标题、不要 slug、不要确认弹窗、不要选分类。
  // 敲完回车走人 —— 故 `direct_commit`,跳过三段引导。
  //
  // 唯一自动带的是当时的上下文(`BotContext` 里已有 view + selection,是免费的):
  // 三周后翻到这条,你还知道当时在看什么。
  //
  // partner 也给 —— 让协作者随手丢想法价值很高、风险很低(隔离目录 + 强制署名 + 只写不读)。
  {
    schema_version: 1,
    id: "notebook.capture.fleeting",
    label: "记录杂思",
    domain: "memory",
    affinity: ["act", "home", "runs", "workitem", "projects"],
    when: "冒出一个想法、一句判断、一条根因,先接住,以后再整理。",
    runtime: "panel",
    tools: ["notebook.capture"],
    commits: ["notebook.capture"],
    audiences: ["founder", "partner"],
    direct_commit: true,
  },

  // ── 新建项目 ────────────────────────────────────────────────────────────
  //
  // 写路**已经存在**(`intent{target:project}`),这个行动只是给它一个引导壳:
  // 把「我想做个 X」变成填好 slug/title/content/area/category/goals 的结构化提案。
  //
  // ⚠️ `exposure` / `budget` / `status` 刻意不在 intent 契约里(ADR 0071 §4 / 0073 裁决 D),
  // 引导流程也**不许**"帮用户想起来"这些字段。
  //
  // ① 澄清阶段的纪律:**能从 snapshot 推的绝不问** —— area/category/关联 goal 都该是预填下拉。
  // 问题数量就是这个面的摩擦,摩擦决定它会不会被用。
  {
    schema_version: 1,
    id: "project.create",
    label: "新建项目",
    domain: "project",
    affinity: ["act", "projects", "goals", "map"],
    when: "有一件要持续投入的事,需要在 OC 里立成项目并归到某个领域。",
    runtime: "panel",
    tools: ["context.read", "declaration.upsert"],
    commits: ["declaration.upsert"],
    audiences: ["founder"],
  },

  // ── idea 论证(必须分岔)─────────────────────────────────────────────────
  //
  //   论证 ─┬─ 够格   → declaration.upsert(项目) 或 workitem.create
  //         └─ 不够格 → notebook.capture{idea} 存档,留下"为什么当时判断不做"
  //
  // **「论证不通过」是一等出口,不是失败。** 少了这一支,每个 idea 都会被推成项目,
  // 这个行动就变成项目生产机 —— 而 area/goal 那套「注意力有配额」(ADR 0076)正是防这个的。
  //
  // 走 hermes:它要多轮追问 + 查历史结论 + 对照配额,是典型的"需要记住"的编排。
  {
    schema_version: 1,
    id: "idea.appraise",
    label: "idea 论证",
    domain: "goal",
    affinity: ["act", "goals", "projects", "home"],
    when: "有个想法,想判断值不值得占注意力;结论可能是做,也可能是明确不做。",
    runtime: "hermes",
    tools: [
      "recall.notebook",
      "context.read",
      "declaration.upsert",
      "workitem.create",
      "notebook.capture",
    ],
    commits: ["declaration.upsert", "workitem.create", "notebook.capture"],
    audiences: ["founder"],
  },

  // ── 上浮结论 ────────────────────────────────────────────────────────────
  //
  // 这是全系统唯一不可替代的位置。memory-plane 里那道**上浮门**一直悬着:结论要从流水上浮进
  // 长期记忆,但**上浮必须有人工门**,而系统里一直没有那道门。
  //
  // **Cockpit 就是那道门** —— 它是全系统唯一「人正在做判断」的地方。你放行一个 block、
  // 完成一个 WorkItem 时脑子里那句"以后别这么干",目前只能死在 card comment 里 ——
  // 那是流水,没人会读第二遍。
  //
  // 顺着「本轮不做自由文本写入」那条裁定设计,而不是绕过它:
  // 两段式(系统依据 receipt 起草 → 人改+确认)+ append-only + 强制 provenance。
  {
    schema_version: 1,
    id: "notebook.deposit",
    label: "上浮结论",
    domain: "memory",
    // `runs` 兼管回执历史 —— 「记录」已降为该页的二级抽屉(`?v=runs&hist=1`)。
    affinity: ["act", "runs", "workitem", "home"],
    when: "刚做完一次判断,把「以后别这么干」写成能被未来检索到的结论。",
    runtime: "hermes",
    tools: ["context.read", "recall.notebook", "notebook.capture"],
    commits: ["notebook.capture"],
    audiences: ["founder"],
  },
] as const;
