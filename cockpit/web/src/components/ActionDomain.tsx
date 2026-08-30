import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CircleAlert, Loader2, Zap } from "lucide-react";
import { DomainHeading } from "./DomainBits";
import { EmptyState } from "./States";
import { RefLink } from "./RefLink";
import { useToast } from "../toast";
import { ApiError, captureNote, fetchActionFlows } from "../api";
import { navigateWithParams, useParam } from "../url";
import type { ActionDomainKey, ActionFlowDescriptor } from "../../../contract/action-flow";
import type { NoteCaptureResult } from "../../../contract/notebook";
import type { NavKey } from "../nav";

/**
 * 九域的人读名，来自 ActionFlow 契约的闭集。
 *
 * 左栏按域分组而不是拉一条扁平列表,是因为行动会持续变多(§3.4「防菜单地狱」),
 * 而扁平列表随条数线性变长 —— 那正是 ADR 0062「tip 尺寸 = 创始人带宽,恒定」要防的。
 * 分组之后长的是组内条数,组数恒为九。
 */
const DOMAIN_LABEL: Record<ActionDomainKey, string> = {
  goal: "目标",
  project: "项目",
  task: "工作",
  team: "团队",
  infra: "基础设施",
  cockpit: "座舱",
  memory: "记忆",
  context: "上下文",
  system: "系统",
};

/**
 * 行动面(主动) —— 与消息甲板(被动)方向相反的那个编译面。
 *
 * 甲板把无界系统状态**压缩**成一眼可决的异常(接收者=人);
 * 这里把一句模糊话**放大**成意图最显著的结构化上下文(接收者=agent)。
 * 权威设计:`one-creator/docs/design/30-interfaces/cockpit.md`。
 *
 * ## 三条铁律,每条都对应本文件里一段代码
 *
 * ① **没有落点的行动不许存在。** 契约层 `assertActionFlows` 在 panel 启动时就断言过一次;
 *    这里只渲染,永远不会出现一个"点完什么都没发生"的按钮。
 * ② **canvas 是「未落盘的提案」,不是编辑器。** 下面那块 textarea 没有文件树、不能命名、
 *    没有历史;它的终点是 **commit**,不是「保存」。一旦提交,正文归属立刻转移到私域,
 *    cockpit 不再持有 —— 所以提交后只留 `notebook://` 引用；它可进入 Cockpit 的只读
 *    Notebook 落点，但编辑权仍留在 Obsidian，不因此复制正文或新增写面。
 * ③ **不因为多了入口就多一套写权限。** 提交打到既有写路(`/api/notebook/capture`),
 *    不新增任何 authority。
 *
 * ## 为什么后台不可用时是"明说",不是"降级硬答"
 *
 * `runtime: "agent"` 的行动需要多轮 + 记忆 + 技能，统一进入 Omnigent 工作台。
 * Cockpit 不代理 transcript、事件、终端或文件，也不再维护第二份 Session 索引。
 */
export function ActionDomain({
  view,
  selection,
  onLaunchProject,
}: {
  /** 当前视野 —— 只影响排序(亲和视图置顶),不影响可见性。 */
  view: NavKey;
  /** 当前选中对象;作为**白捡的 provenance** 一起落进笔记(三周后你还知道当时在看什么)。 */
  selection?: string;
  /** 「新建项目」复用既有创建器 —— 写路已经存在,行动只是给它一个入口。 */
  onLaunchProject?: () => void;
  // 注:`onUiAction` 随 `ActionConversation` 一并移除 —— 本地编排器没了,
  // 这个面里不再有"对话里冒出一个 ui.* 动作"这回事(ADR 0088)。
}) {
  const [flows, setFlows] = useState<ActionFlowDescriptor[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [activeId, setActiveId] = useState<string | null>(null);
  /**
   * 升舱种子(action-plane §6)—— 浮窗里那句话被原样带过来。
   *
   * 放 URL 不放组件内存:可分享、可后退,且不制造第二处"人刚才说了什么"的真相。
   * 用完即清 —— 它是**一次性交接**,不是这个面的状态;留着会在下次打开时诈尸。
   */
  const [seed, setSeed] = useParam("seed");
  useEffect(() => {
    let alive = true;
    fetchActionFlows(view)
      .then((res) => {
        if (!alive) return;
        setFlows(res.flows);
        setFailed(false);
      })
      .catch(() => {
        if (!alive) return;
        // 目录拉不到 = 这个面**没有内容**,不是"空目录"。别用空数组冒充。
        setFlows(null);
        setFailed(true);
      });
    return () => {
      alive = false;
    };
  }, [view]);

  // 带着种子进来 → 直接落到零摩擦那一档。**不猜意图**:杂思是唯一"接住就不会错"的出口
  // (存下来永远比丢掉好),其余行动都有真实副作用,不能替人选。
  useEffect(() => {
    if (seed && activeId === null) setActiveId("notebook.capture.fleeting");
  }, [seed, activeId]);

  const active = useMemo(
    () => flows?.find((flow) => flow.id === activeId) ?? null,
    [flows, activeId],
  );

  /**
   * 按域分组,组内保持服务端给的排序(亲和视图置顶 → id 稳定序)。
   *
   * 组的出现顺序 = 该组里最靠前那条的次序 —— 这样「当前视野最相关的那个域」自然浮到最上面,
   * 而不是拿一个写死的域顺序去覆盖亲和排序。
   */
  const grouped = useMemo(() => {
    if (!flows) return null;
    const buckets = new Map<ActionDomainKey, ActionFlowDescriptor[]>();
    for (const flow of flows) {
      const bucket = buckets.get(flow.domain);
      if (bucket) bucket.push(flow);
      else buckets.set(flow.domain, [flow]);
    }
    return [...buckets.entries()];
  }, [flows]);

  if (failed) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="发起" />
        <EmptyState
          icon={CircleAlert}
          tone="bad"
          title="发起方式暂不可用"
          hint="面板服务没能取得可用入口；系统不会展示无法兑现的动作。"
        />
      </section>
    );
  }

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="发起" />
      <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
        直接说你想完成什么，系统会在执行前明确目标、上下文和落点；左侧是常用快捷方式。
      </p>

      <div className="oc-act-layout">
        {/* ── Action 专栏 ───────────────────────────────────────────── */}
        <nav className="grid content-start gap-3" aria-label="行动专栏">
          {flows === null && (
            <span className="text-xs" style={{ color: "var(--muted)" }}>
              正在取行动目录…
            </span>
          )}
          {grouped?.map(([domain, items]) => (
            <div key={domain} className="grid gap-1.5">
              <span
                className="px-0.5 text-[10px] font-bold uppercase tracking-wider"
                style={{ color: "var(--muted)" }}
              >
                {DOMAIN_LABEL[domain]}
              </span>
              {items.map((flow) => {
                return (
                  <button
                    key={flow.id}
                    type="button"
                    className="oc-act-item"
                    aria-pressed={activeId === flow.id}
                    onClick={() => setActiveId(flow.id === activeId ? null : flow.id)}
                    title={flow.when}
                  >
                    <span className="flex items-center gap-2">
                      <Zap size={13} aria-hidden style={{ color: "var(--muted)" }} className="flex-none" />
                      <strong className="truncate">{flow.label}</strong>
                      {flow.direct_commit && <span className="oc-tag">立即记录</span>}
                      {flow.runtime === "agent" && <span className="oc-tag">协作完成</span>}
                    </span>
                    <span className="mt-1 block text-[11px] leading-snug" style={{ color: "var(--muted)" }}>
                      {flow.when}
                    </span>
                  </button>
                );
              })}
            </div>
          ))}
          {flows?.length === 0 && (
            <EmptyState
              icon={Zap}
              tone="good"
              title="当前没有可用快捷方式"
              hint="仍可在右侧直接描述你想完成的事。"
            />
          )}

        </nav>

        {/* ── canvas:未落盘的提案 ──────────────────────────────────── */}
        <div className="min-w-0">
          {active === null && (
            <div className="oc-act-card">
              <strong style={{ color: "var(--ink)" }}>和 Agent 一起完成工作</strong>
              <span className="text-xs" style={{ color: "var(--muted)" }}>
                Agent 切换、多会话、历史、终端和文件统一由执行台管理。Cockpit 只保留业务看板、
                状态与入口，不复制运行时会话。
              </span>
              <div className="flex justify-end">
                <button type="button" className="oc-btn" onClick={() => navigateWithParams({
                  v: "workbench", workbench: "execution",
                })}>
                  打开执行台
                </button>
              </div>
            </div>
          )}

          {/*
            分派按**契约字段**,不按 id 硬编码 —— 加一个行动不该回来改这里的 if 链。
            `direct_commit` = 零摩擦直提(输入即 commit,跳过三段引导);
            其余 panel 行动走多轮对话(① 澄清 → ② 草稿 → ③ 落点确认)。
          */}
          {active?.direct_commit && (
            <CaptureCanvas
              view={view}
              selection={selection}
              seed={seed}
              onSeedConsumed={() => setSeed("")}
            />
          )}

          {/*
            零模型档(`runtime: "deterministic"`):
            **不聊天,直接给表**。§3.2① 说得很清楚 —— area/category/关联 goal 都该是
            预填下拉,不是让你打字;问题数量就是这个面的摩擦。
            此前这里挂的是 `ActionConversation`(走 panel 本地编排器),随 ADR 0088 删除。
          */}
          {active && !active.direct_commit && active.runtime === "deterministic" && (
            <div className="oc-act-card">
              <strong style={{ color: "var(--ink)" }}>{active.label}</strong>
              <span className="text-xs" style={{ color: "var(--muted)" }}>
                {active.when}
              </span>
              <span className="text-xs" style={{ color: "var(--muted)" }}>
                系统会使用当前信息预填确定的字段，不需要先额外对话。
              </span>
              {active.id === "project.create" && (
                <div className="flex justify-end">
                  <button
                    type="button"
                    className="oc-btn"
                    disabled={!onLaunchProject}
                    onClick={() => onLaunchProject?.()}
                  >
                    打开创建器
                  </button>
                </div>
              )}
            </div>
          )}

          {/* Agent 协作统一交给执行台；prompt 在这里保持透明，供用户带入原生 Session。 */}
          {active && active.runtime === "agent" && (
            <div className="oc-act-card">
              <strong style={{ color: "var(--ink)" }}>{active.label}</strong>
              <span className="text-xs" style={{ color: "var(--muted)" }}>
                {active.when}
              </span>
              {active.prompt && (
                <pre className="whitespace-pre-wrap rounded border p-3 text-xs"
                  style={{ borderColor: "var(--line)", color: "var(--ink-dim)" }}>
                  {active.prompt}
                </pre>
              )}
              <div className="flex justify-end">
                <button type="button" className="oc-btn" onClick={() => navigateWithParams({
                  v: "workbench", workbench: "execution",
                })}>
                  在执行台中开始
                </button>
              </div>
              <span className="text-[11px]" style={{ color: "var(--muted)" }}>
                Session、消息和执行状态以执行服务为唯一真相；长链路工作仍由 Project Task 跟踪。
              </span>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

/**
 * 记录杂思 —— **零摩擦是硬要求**,否则 capture 必死。
 *
 * 不要标题、不要 slug、不要确认弹窗、不要选分类。敲完 ⌘/Ctrl+Enter 就走人。
 * 问题数量就是这个面的摩擦,摩擦决定它会不会被用。
 */
export function CaptureCanvas({
  view,
  selection,
  seed,
  onSeedConsumed,
}: {
  view: NavKey;
  selection?: string;
  /** 升舱带过来的原话。只用来**预填**,人可以改可以删 —— 它是草稿,不是既成事实。 */
  seed?: string;
  onSeedConsumed?: () => void;
}) {
  const [body, setBody] = useState(seed ?? "");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<NoteCaptureResult | null>(null);
  const area = useRef<HTMLTextAreaElement>(null);
  const toast = useToast();

  useEffect(() => {
    area.current?.focus();
    // 光标落到末尾:预填的目的是省一次重打,不是让人先去点一下才能续写。
    const end = area.current?.value.length ?? 0;
    area.current?.setSelectionRange(end, end);
  }, []);

  // 种子一进输入框就从 URL 摘掉 —— 它是一次性交接,留着会在下次打开这个面时诈尸。
  useEffect(() => {
    if (seed) onSeedConsumed?.();
  }, [seed, onSeedConsumed]);

  const submit = useCallback(async () => {
    const text = body.trim();
    if (!text || busy) return;
    setBusy(true);
    try {
      const result = await captureNote({
        note_kind: "fleeting",
        body: text,
        // 白捡的 provenance:当前视野与选中项。三周后翻到这条,你还知道当时在看什么。
        context: { view, selection },
      });
      setDone(result);
      setBody("");
      toast({ message: "已接住 —— 可交给笔记园丁或编辑助手归档", tone: "ok" });
    } catch (error) {
      const detail =
        error instanceof ApiError ? (error.detail as string) || error.message : String(error);
      // 隐蔽失败是最坑人的:写不进去就说写不进去,不假装已受理。
      toast({ message: `没写进去:${detail}`, tone: "crit" });
    } finally {
      setBusy(false);
    }
  }, [body, busy, selection, toast, view]);

  return (
    <div className="oc-act-card">
      <div className="flex items-baseline justify-between gap-3">
        <strong style={{ color: "var(--ink)" }}>记录杂思</strong>
        <span className="text-[11px]" style={{ color: "var(--muted)" }}>
          记入笔记收件箱 · 只新建、不覆写
        </span>
      </div>

      <textarea
        ref={area}
        className="oc-act-input"
        rows={8}
        value={body}
        placeholder="冒出来的想法、一句判断、一条根因…… 先接住,以后再整理。"
        onChange={(e) => setBody(e.target.value)}
        onKeyDown={(e) => {
          if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
            e.preventDefault();
            void submit();
          }
        }}
      />

      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[11px]" style={{ color: "var(--muted)" }}>
          自动带上「{view}
          {selection ? ` · ${selection}` : ""}」作为出处
        </span>
        <button
          type="button"
          className="oc-btn action-primary"
          disabled={!body.trim() || busy}
          onClick={() => void submit()}
        >
          {busy ? <Loader2 size={13} aria-hidden className="animate-spin" /> : null}
          {busy ? "写入中…" : "接住(⌘/Ctrl+Enter)"}
        </button>
      </div>

      {done && (
        <div className="grid gap-1 text-[11px]" style={{ color: "var(--muted)" }}>
          <span>已落账。正文交给笔记服务保管，座舱只留可追溯引用：</span>
          {/* Notebook 已有只读落点：这里回到刚创建的精确笔记；编辑仍由外部编辑器负责。 */}
          <RefLink refItem={{ label: done.relpath, href: done.ref }} />
        </div>
      )}
    </div>
  );
}
