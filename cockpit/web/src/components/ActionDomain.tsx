import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CircleAlert, Loader2, Zap } from "lucide-react";
import { DomainHeading } from "./DomainBits";
import { EmptyState } from "./States";
import { RefLink } from "./RefLink";
import { AgentChat } from "./AgentChat";
import { SessionList } from "./SessionList";
import { useToast } from "../toast";
import { ApiError, captureNote, fetchActionFlows } from "../api";
import { useParam } from "../url";
import type { ActionFlowDescriptor } from "../../../contract/action-flow";
import type { SemanticDomain } from "../../../contract/semantic";
import type { NoteCaptureResult } from "../../../contract/notebook";
import type { NavKey } from "../nav";

/**
 * 九域的人读名 —— **复用既有 `SemanticDomain`,不发明第二套分类**(action-plane §3.3)。
 *
 * 左栏按域分组而不是拉一条扁平列表,是因为行动会持续变多(§3.4「防菜单地狱」),
 * 而扁平列表随条数线性变长 —— 那正是 ADR 0062「tip 尺寸 = 创始人带宽,恒定」要防的。
 * 分组之后长的是组内条数,组数恒为九。
 */
const DOMAIN_LABEL: Record<SemanticDomain, string> = {
  goal: "目标",
  project: "项目",
  task: "任务",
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
 *    cockpit 不再持有 —— 所以提交后我们只留一个**不可导航**的 `notebook://` 引用。
 * ③ **不因为多了入口就多一套写权限。** 提交打到既有写路(`/api/notebook/capture`),
 *    不新增任何 authority。
 *
 * ## 为什么后台不可用时是"明说",不是"降级硬答"
 *
 * `runtime: "hermes"` 的行动需要多轮 + 记忆 + 技能,那条链路要经 Runner Relay 中继到
 * Hermes Gateway。**它没通就说没通** —— 拿本地小模型硬编一个答案,比不回答更坏。
 * 这是 snapshot 那套 `nil / empty / zero` 三态的同一条精神。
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
  /**
   * 当前会话(L2)。为空 = 还没开始 —— **不在点行动时建会话**,那样每点一下就多一条空会话,
   * 历史立刻变垃圾场。会话在**第一轮真的发出去时**才创建(这也正是 ChatGPT 的行为),
   * 或者由人显式点左栏的 +。
   */
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sessionReload, setSessionReload] = useState(0);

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
    const buckets = new Map<SemanticDomain, ActionFlowDescriptor[]>();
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
        <DomainHeading title="行动" />
        <EmptyState
          icon={CircleAlert}
          tone="bad"
          title="行动目录不可用"
          hint="面板服务没能给出行动闭集。这里不会拿一份猜出来的菜单冒充可用动作。"
        />
      </section>
    );
  }

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="行动" />
      <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
        收件箱是系统对你说话,这里是你对系统说话。每一个行动都有明确落点 —— 跑完必然有东西落在私域。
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
                // 注:此前这里按 `hermes_runtime_available` 把后台档整个置灰。
                // ADR 0088 之后不这么做了 —— **可达性不该由一个静态标志预判**:
                // 中继失败时 AgentChat 会按四分档明说是哪一种(没配/key 空/不可达/run 失败),
                // 那比一个灰按钮信息量大得多,也不会在后台其实活着时把人挡在外面。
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
                      {flow.direct_commit && <span className="oc-tag">直提</span>}
                      {flow.runtime === "hermes" && <span className="oc-tag">后台</span>}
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
              title="当前身份没有可用行动"
              hint="行动目录按 principal 过滤;这不是错误。"
            />
          )}

          {/*
            会话历史放在行动专栏**下面**,不是上面 —— 这个面的主语是「我现在要干什么」,
            历史是回看。ChatGPT 把历史放最上是因为它没有别的东西可放。
          */}
          <div className="mt-1 border-t pt-3" style={{ borderColor: "var(--line)" }}>
            <SessionList
              activeId={sessionId}
              onOpen={setSessionId}
              reloadToken={sessionReload}
            />
          </div>
        </nav>

        {/* ── canvas:未落盘的提案 ──────────────────────────────────── */}
        <div className="min-w-0">
          {active === null && (
            <div className="oc-act-card">
              <strong style={{ color: "var(--ink)" }}>直接问后台</strong>
              <span className="text-xs" style={{ color: "var(--muted)" }}>
                左边的行动是**引导**(声明了出口的固定三段);不选也行 ——
                下面直接接的是**后台那个 agent**,它有全部数据与工具。
                座舱本身只做导航与讲解,不在这里假装干活。
              </span>
              <AgentChat
                sessionId={sessionId}
                onSessionChange={setSessionId}
                onSessionUpdated={() => setSessionReload((value) => value + 1)}
              />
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
            零模型档(`runtime: "panel"`,ADR 0088 里叫 deterministic):
            **不聊天,直接给表**。§3.2① 说得很清楚 —— area/category/关联 goal 都该是
            预填下拉,不是让你打字;问题数量就是这个面的摩擦。
            此前这里挂的是 `ActionConversation`(走 panel 本地编排器),随 ADR 0088 删除。
          */}
          {active && !active.direct_commit && active.runtime === "panel" && (
            <div className="oc-act-card">
              <strong style={{ color: "var(--ink)" }}>{active.label}</strong>
              <span className="text-xs" style={{ color: "var(--muted)" }}>
                {active.when}
              </span>
              <span className="text-xs" style={{ color: "var(--muted)" }}>
                这一档**零模型** —— 该填的字段都能从当前快照预填,不必先聊一轮。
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
              <span className="text-[11px]" style={{ color: "var(--muted)" }}>
                出口:{active.commits.join(" / ")}
              </span>
            </div>
          )}

          {/*
            后台档(`runtime: "hermes"`,ADR 0088 里叫 agent):行动自带的 `prompt`
            当开场白送进**同一个** AgentChat —— 不为行动另开一套会话实现。
            Gateway 不可达时由 AgentChat 自己明说不可达(relayError 四分档),
            这里不再放一块写死的"未接入"占位。
          */}
          {active && active.runtime === "hermes" && (
            <div className="oc-act-card">
              <strong style={{ color: "var(--ink)" }}>{active.label}</strong>
              <span className="text-xs" style={{ color: "var(--muted)" }}>
                {active.when}
              </span>
              <AgentChat
                flow={active}
                context={{ view, selection }}
                sessionId={sessionId}
                onSessionChange={setSessionId}
                onSessionUpdated={() => setSessionReload((value) => value + 1)}
              />
              <span className="text-[11px]" style={{ color: "var(--muted)" }}>
                出口:{active.commits.join(" / ")}(落盘仍回确认门)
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
function CaptureCanvas({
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
      toast({ message: "已接住 —— 可交给 Notebook Authority 的园丁/编辑能力归档", tone: "ok" });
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
          落 notebook/inbox · 只新建、不覆写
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
          <span>已落盘。正文归属已转移到私域 —— cockpit 只留一个引用:</span>
          {/* `notebook://` 判成不可导航 → 走复制。诚实优于假装能打开。 */}
          <RefLink refItem={{ label: done.relpath, href: done.ref }} />
        </div>
      )}
    </div>
  );
}
