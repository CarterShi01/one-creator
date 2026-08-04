/**
 * Notebook 契约 —— 权威设计见 `one-creator/docs/design/action-plane.md` §8。
 *
 * ## notebook 在 cockpit 里的核心价值:跨时间的自我一致性
 *
 * Cockpit 的五个域全是**当下与应然**:workitem/run = 现在在跑什么,goal/area = 应该在乎什么,
 * record = 刚才发生了什么。**唯独没有「我过去想明白了什么」** —— 结果是每次异常都在无记忆地
 * 重新判断,同一个坑踩两次也没人拦。
 *
 * notebook 补的就是这一轴。对人是"别重复踩坑",对 agent 是"意图保真的先验"。
 * 它不是第六个真相域,是横切在其它五域上的一层先验。
 *
 * **四个接点**(② 前三条不加频道;④ 是 ADR 0090 新增的只读页):
 * · ① 读 —— bot 的一个检索工具(`recall.notebook`),答案带引用
 * · ② 写 —— 行动面的 capture / deposit(本文件)
 * · ③ 觉 —— 园丁/周报异常进 `messages`,复用 `origin.kind:"project"`,零契约改动
 * · ④ **浏览 —— 只读页 `NotebookDomain`(ADR 0090)**
 *
 * ## ④ 为什么推翻了"它没有自己的页面"
 *
 * 旧裁决的论据是"Obsidian 已是最佳编辑器"。那句论证的是**编辑**,不是**浏览** ——
 * 而 ①②③ **全是给 agent 的接口**(检索带引用 / 结构化 capture / 异常上报),
 * **没有一条覆盖"人打开看原文"**。人需要回看的时刻恰恰是已经在座舱里干活时,
 * 切到 Obsidian 是一次上下文切换 —— 旧裁决承认了 §8.1 的价值,却没给通路。
 *
 * ## 明确不做(仍然成立)
 * · ❌ cockpit 里做笔记编辑器 / markdown 富文本 —— Obsidian 仍是唯一编辑器;
 *      ④ 只读,且刻意 `<pre>` 原文(需求就是"看原文",富文本恰恰把原文藏起来)
 * · ❌ 把索引一次铺平 —— "无界内容灌进有界带宽"仍成立,故 ④ 用**搜索 + 目录分组 + 默认折叠**
 * · ❌ 正文进快照 —— ADR 0062 恒 metadata-only,④ 的正文走按需端点 `/api/notebook/read`
 * · ❌ 公网反代 SilverBullet(与「公网 Cockpit 不反代私域 WebUI」同构铁律)
 */

/**
 * 一条 capture 的性质。**三种共用同一条写路**(同一个 L0 工具),差别只在 frontmatter 与前置引导。
 *
 * · `fleeting` —— 杂思。零摩擦、单轮、无 provenance 要求。Zettelkasten 的 fleeting note,
 *                 后续由 `notebook-manager` profile 提炼成 permanent note。
 * · `deposit`  —— 上浮结论。**必须**带 provenance;两段式(系统起草 → 人改+确认)。
 *                 这是 memory-plane 里那道悬了很久的**上浮门** —— cockpit 是全系统唯一
 *                 「人正在做判断」的地方,所以它就是那道门。
 * · `idea`     —— idea 论证不通过时的存档,留下"为什么当时判断不做"。
 */
export const NOTE_KINDS = ["fleeting", "deposit", "idea"] as const;
export type NoteKind = (typeof NOTE_KINDS)[number];

/** 与 `contract/intent.ts` 的 `MAX_CONTENT` 同口径 —— 自由文本一律同一个上限。 */
export const NOTE_MAX_BODY = 20000;
export const NOTE_MAX_TITLE = 200;

/**
 * capture 请求。
 *
 * ⚠️ **没有 `slug` / `path` / `filename` 字段,这是刻意的。**
 * 落盘文件名一律由**服务端**从时间戳生成 —— 这一条直接消灭 `contract/intent.ts` 注释里
 * 记录过的那整类 `../../` 路径穿越(那里的 `slug` 一路流到 `os.path.join` 且不做 sanitize)。
 * 公网侧不发明字段;私域 `validate()` 是最后一道构造式校验。
 */
export interface NoteCaptureRequest {
  note_kind: NoteKind;
  body: string;
  title?: string;
  /** deposit 必填:`receipt://<id>` / `kanban://<board>/<card>` / `workitem://<key>`。 */
  source_ref?: string;
  /**
   * 白捡的 provenance —— 由 panel 从当前视野补,**不由模型编造**。
   * 三周后翻到这条杂思,你还知道当时在看什么。
   */
  context?: { view?: string; selection?: string };
}

export interface NoteCaptureResult {
  ok: true;
  note_kind: NoteKind;
  /** 相对 vault 根的落点,形如 `inbox/2026-08-01T142311Z-fleeting.md`。 */
  relpath: string;
  bytes: number;
  /** 可粘贴的引用;在 cockpit 里**不可导航**(正文在 Obsidian),只提供复制。 */
  ref: string;
}

/** `deposit` 必须有出处 —— 没有 provenance 的"结论"三周后就变成又一条无源杂思。 */
export function noteCaptureRejection(request: NoteCaptureRequest): string | null {
  const body = request.body?.trim() ?? "";
  if (!body) return "正文不能为空";
  if (body.length > NOTE_MAX_BODY) return `正文最多 ${NOTE_MAX_BODY} 字`;
  if ((request.title?.length ?? 0) > NOTE_MAX_TITLE) return `标题最多 ${NOTE_MAX_TITLE} 字`;
  if (!NOTE_KINDS.includes(request.note_kind)) return "未知的 note_kind";
  if (request.note_kind === "deposit" && !request.source_ref?.trim()) {
    return "上浮结论必须带 source_ref(出处),否则三周后无从追溯";
  }
  return null;
}

/**
 * `notebook://<relpath>` —— cockpit 里**判成不可导航**,走"复制引用"。
 *
 * 这不是降级,是诚实:cockpit 明确告诉你"正文在 Obsidian 里,这是钥匙",
 * 而不是假装自己能打开它。RefLink 的既有纪律 —— 破一次承诺,以后就没人点了。
 */
export function notebookRef(relpath: string): string {
  return `notebook://${relpath.replace(/^\/+/, "")}`;
}
