import { useCallback, useEffect, useMemo, useState } from "react";
import { LayoutList, Rows3, X } from "lucide-react";
import { MessageCard } from "./MessageCard";
import { DecisionQueue } from "./DecisionQueue";
import { EmptyState } from "./States";
import { bySeverityDesc, actionabilityOf, type Actionability } from "../attention";
import { useToast } from "../toast";
import { useTriage, type TriageState } from "../triage";
import { useParam } from "../url";
import type { MessageWorkItemLinks } from "../message-links";
import type { MessageGroup, MessageItem } from "../types";

/**
 * **主切分 = 可行动性**(PARA 核心原则)。开甲板的第一句问的不是"这条从哪来",
 * 是"**这条要不要我动**"。判据在 `attention.ts::actionabilityOf`。
 */
const LENSES: { key: Actionability | "all"; label: string; hint: string }[] = [
  { key: "all", label: "全部", hint: "不分档" },
  { key: "decide", label: "等我拍板", hint: "阻塞在你身上 —— 有就地可按的动作,或它定义上就拦着你" },
  { key: "know", label: "该我知道", hint: "系统在告诉你状态,现在不需要你动" },
  { key: "noise", label: "可忽略", hint: "severity=ok —— 存着,但不占你的带宽" },
];

/** 筛选镜(§2)—— **次级**筛选,不是主切分;只过滤,不改排序法则(§7)。 */
const FILTERS: { key: MessageGroup | "all"; label: string }[] = [
  { key: "all", label: "全部来源" },
  { key: "decision", label: "决策" },
  { key: "digest", label: "早报" },
  { key: "workflow", label: "工作流" },
  { key: "infra", label: "基建" },
  { key: "cost", label: "成本" },
];

/** §7:可见项超过此数时,info + ok 折进 MoreCollapsed。critical/high 永不折。 */
const VISIBLE_THRESHOLD = 12;

/**
 * 消息甲板 = 创始人**每天第一眼**落的地方,所以它的核心动词不是"看",是"消掉"。
 * 分诊(已处理 / 稍后)与键盘流(j/k · e · s · u · Enter)都是为了让一次开机能把甲板扫空;
 * 分诊只是本机阅读状态,不写真相(见 `triage.ts` 的自限三条)。
 */
export function MessageDeck({
  messages,
  generatedAt,
  keyboard = true,
  onNote,
  links,
  onOpenWorkItem,
  onOpenBoardCard,
}: {
  messages: MessageItem[];
  /** 写进给手的简报抬头。 */
  generatedAt: string;
  /** 有弹层打开时由 Shell 关掉,避免和输入框抢键。 */
  keyboard?: boolean;
  onNote?: (item: MessageItem) => void;
  /** 消息 → 工作项的派生指针(见 message-links.ts)。 */
  links?: MessageWorkItemLinks;
  onOpenWorkItem?: (taskId: string) => void;
  /** 决策队列里 `cockpit://board/...` 动作的落点(打开该卡抽屉)。 */
  onOpenBoardCard?: (board: string, cardId: string) => void;
}) {
  // 主切分(可行动性)与次级筛选(来源)都镀在地址栏:
  // "只看卡在我这里的" / "只看基建" 这两种习惯才能被收藏下来。
  // 参数名用 `act` 而不是 `lens`:团队频道已占了 `lens`。
  // 两个频道虽不同屏,但共用一个 query 键意味着切频道时会带着对方的值跑 ——
  // 现在靠“认不出就回退 all”掩着,哪天两边碰巧有同名镜头就是静默串镜。
  const [lensRaw, setLensRaw] = useParam("act", { defaultValue: "all" });
  const lens = (LENSES.some((l) => l.key === lensRaw) ? lensRaw : "all") as Actionability | "all";
  const [filterRaw, setFilterRaw] = useParam("f", { defaultValue: "all" });
  const filter = (FILTERS.some((f) => f.key === filterRaw) ? filterRaw : "all") as
    | MessageGroup
    | "all";
  const [expanded, setExpanded] = useState(false);
  const [cursor, setCursor] = useState(0);
  /**
   * 队列 / 列表双模式(P2-11)。默认列表用于快速总览,
   * 需要一次只处理一条时可显式切到队列,选择仍镀在 URL 里。
   */
  const [mode, setMode] = useParam("mode", { defaultValue: "list" });
  const queueMode = mode === "queue";
  /** 从运行页带过来的作用域:只看指向某个工作项的消息。值是 opaque 工作项 id。 */
  const [workItemFilter, setWorkItemFilter] = useParam("wi");
  /**
   * 选中高亮**只在用过键盘之后**才出现。
   * 否则每次打开面板第一张卡都自带一块高亮底色 —— 那是在告诉人"这条被选中了",
   * 可他并没有选过任何东西,颜色就成了纯噪声。
   */
  const [keyboardActive, setKeyboardActive] = useState(false);

  const triage = useTriage(messages);
  const toast = useToast();

  /**
   * 所有分诊动作都走这里 —— **动作与撤销必须同处发生**。
   *
   * 原来按 `e` 之后卡片瞬间消失,唯一提示是筛选栏末尾一行小字从"已消掉 1"变成"已消掉 2",
   * 撤销则藏在一个没人知道的 `u`。破坏性操作 + 零反馈 + 撤销在别处 = 每次误消都是一次恐慌。
   *
   * 措辞也一并改诚实:这里做的是"我不看了",不是"我处理完了"。分诊只写本机 localStorage、
   * 不改真相(triage.ts 的自限三条),那 UI 上就不能用"已处理"去冒充一个它没做的动作。
   */
  const markWithUndo = useCallback(
    (item: MessageItem, state: TriageState) => {
      triage.mark(item.id, state);
      toast({
        message: state === "done" ? `已收起:${item.summary}` : `稍后再看(2 小时):${item.summary}`,
        tone: "info",
        key: "triage",
        action: { label: "撤销", onAct: () => triage.restore(item.id) },
      });
    },
    [triage, toast],
  );

  // 两道镜头串联:先按可行动性(主),再按来源(次)。两者都只过滤,不改排序口径。
  // 工作项预筛在最外层:它是从运行页带过来的作用域,不是一道镜头,
  // 下面两排 chip 的计数应该跟着它走 —— 否则数字对不上,人就不再信它。
  //
  // ★ 带着 `wi` 进来时**绕过分诊**。分诊是"今天我不看了"的日常带宽管理;
  //   带着工作项进来是定向查询"关于这件事都来过什么"。后者不该被前者藏起来 ——
  //   那会让运行页角标上的数与这里看到的条数对不上,而对不上的徽标等于没有徽标。
  const scoped = useMemo(
    () => (workItemFilter
      ? messages.filter((m) => links?.byMessage.get(m.id)?.id === workItemFilter)
      : triage.visible),
    [messages, triage.visible, workItemFilter, links],
  );
  const byLens = useMemo(
    () => (lens === "all" ? scoped : scoped.filter((m) => actionabilityOf(m) === lens)),
    [scoped, lens],
  );
  // 标题从全量指针里取,不从 `scoped` 里取 —— 那几条全被 triage 掉了也得知道在看哪个工作项
  const workItemTitle = workItemFilter
    ? [...(links?.byMessage.values() ?? [])].find((item) => item.id === workItemFilter)?.title
    : undefined;
  const filtered = useMemo(
    () => (filter === "all" ? byLens : byLens.filter((m) => m.group === filter)),
    [byLens, filter],
  );
  // 后端已按 severity desc 预排;这里再排一次是防御 —— critical 必须永远置顶。
  const sorted = useMemo(() => bySeverityDesc(filtered), [filtered]);

  const overflowing = sorted.length > VISIBLE_THRESHOLD;
  // 队列模式不折叠:它本来就一次只给一条,再藏一半就成了“你看不到的那些也不存在”
  const shown =
    !queueMode && overflowing && !expanded
      ? sorted.filter((m) => m.severity === "critical" || m.severity === "high")
      : sorted;
  const collapsedCount = sorted.length - shown.length;
  const handledCount = triage.doneCount + triage.snoozedCount;

  // 消掉一条后光标不该跑掉:列表变短时把它夹回最后一条
  useEffect(() => {
    setCursor((c) => Math.max(0, Math.min(c, shown.length - 1)));
  }, [shown.length]);

  useEffect(() => {
    if (!keyboard) return;

    function onKeyDown(e: KeyboardEvent) {
      const el = e.target as HTMLElement | null;
      if (el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.isContentEditable)) return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;

      const current = shown[cursor];
      switch (e.key) {
        case "j":
        case "ArrowDown":
          e.preventDefault();
          setKeyboardActive(true);
          setCursor((c) => Math.min(c + 1, shown.length - 1));
          return;
        case "k":
        case "ArrowUp":
          e.preventDefault();
          setKeyboardActive(true);
          setCursor((c) => Math.max(c - 1, 0));
          return;
        case "e":
          if (current) {
            e.preventDefault();
            setKeyboardActive(true);
            markWithUndo(current, "done");
          }
          return;
        case "s":
          if (current) {
            e.preventDefault();
            setKeyboardActive(true);
            markWithUndo(current, "snoozed");
          }
          return;
        case "u":
          if (triage.lastId) {
            e.preventDefault();
            triage.restore(triage.lastId);
            toast({ message: "已撤销，那条又回到甲板上了", tone: "ok", key: "triage" });
          }
          return;
        default:
      }
    }

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [keyboard, shown, cursor, triage, markWithUndo, toast]);

  return (
    <section>
      {/*
        标题只留名词。原来是"消息 · 现在需要你"+ 一句快捷键说明 —— 前半句在解释这个页面
        存在的理由(左栏点进来的人已经知道了),后半句把快捷键当公告栏挂着。
        快捷键收进 kbd 小件:认得的人一眼认得,不认得的人也不会被一句中文说明教会。
      */}
      <div className="oc-page-head mb-3">
        <h1 className="oc-page-title">消息</h1>
        <div className="flex items-center gap-2">
          {keyboard && (
            <div className="oc-keyhint" aria-hidden>
              <kbd>J</kbd>
              <kbd>K</kbd>
              <span>移动</span>
              <kbd>E</kbd>
              <span>收起</span>
              <kbd>S</kbd>
              <span>稍后</span>
              <kbd>U</kbd>
              <span>撤销</span>
            </div>
          )}
          <div className="oc-segment" role="group" aria-label="阅读模式">
            <button
              type="button"
              aria-pressed={queueMode}
              onClick={() => setMode("queue")}
              title="队列:一次只给一条,做完自动推下一条"
            >
              <Rows3 size={13} aria-hidden />
              队列
            </button>
            <button
              type="button"
              aria-pressed={!queueMode}
              onClick={() => setMode("list")}
              title="列表:一屏看完今天整体如何"
            >
              <LayoutList size={13} aria-hidden />
              列表
            </button>
          </div>
        </div>
      </div>

      {/*
        键盘流的光标移动对读屏原本是**完全无声**的 —— 选中态只靠一圈边框颜色。
        这里把"现在停在哪一条"播出去;toast 那个 live region 负责"刚才发生了什么"。
        两个分开,因为一个是位置、一个是事件,合在一起会互相打断。
      */}
      <p className="sr-only" aria-live="polite">
        {keyboardActive && shown[cursor]
          ? `第 ${cursor + 1} 条,共 ${shown.length} 条:${shown[cursor].summary}`
          : ""}
      </p>

      {workItemFilter && (
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <span className="oc-tag" style={{ color: "var(--ink)", borderColor: "var(--accent)" }}>
            只看指向工作项:{workItemTitle ?? workItemFilter}
          </span>
          <button type="button" className="oc-btn" onClick={() => setWorkItemFilter("")}>
            <X size={13} aria-hidden />
            看全部消息
          </button>
          {onOpenWorkItem && (
            <button type="button" className="oc-btn" onClick={() => onOpenWorkItem(workItemFilter)}>
              回工作项
            </button>
          )}
        </div>
      )}

      <div className="mb-2 flex flex-wrap items-center gap-1.5" role="group" aria-label="可行动性">
        {LENSES.map((l) => {
          const n =
            l.key === "all"
              ? scoped.length
              : scoped.filter((m) => actionabilityOf(m) === l.key).length;
          return (
            <button
              key={l.key}
              type="button"
              aria-pressed={lens === l.key}
              disabled={n === 0 && l.key !== "all"}
              onClick={() => {
                setLensRaw(l.key);
                setExpanded(false);
              }}
              title={l.hint}
              className="oc-lens"
            >
              {l.label}
              <span className="mono" style={{ color: "var(--muted)" }}>
                {n}
              </span>
            </button>
          );
        })}
      </div>

      <div className="mb-3.5 flex flex-wrap items-center gap-1.5" aria-label="消息筛选">
        {FILTERS.map((f) => {
          // 计数直接印在筛选器上。没有计数的筛选器等于让人**点进去才知道是不是空的**
          // —— 六个 chip 就是六次盲点。数字还顺便回答了"今天哪一类在闹"。
          // ★ 计数跟随主镜头 —— 否则选了"等我拍板"后来源 chip 仍显全量数,
          //   点下去却是空的；徽标一旦对不上,人就不再信它。
          const n =
            f.key === "all" ? byLens.length : byLens.filter((m) => m.group === f.key).length;
          return (
            <button
              key={f.key}
              type="button"
              aria-pressed={filter === f.key}
              disabled={n === 0 && f.key !== "all"}
              onClick={() => {
                setFilterRaw(f.key);
                setExpanded(false);
              }}
              className="oc-chip"
            >
              {f.label}
              <span className="mono" style={{ color: "var(--muted)" }}>
                {n}
              </span>
            </button>
          );
        })}

        {handledCount > 0 && (
          <button
            type="button"
            onClick={() => {
              triage.restoreAll();
              toast({ message: `已把 ${handledCount} 条放回甲板`, tone: "ok", key: "triage" });
            }}
            title="分诊只是本机阅读状态,恢复不影响真相"
            className="oc-chip ml-auto"
          >
            已收起 {triage.doneCount} · 稍后 {triage.snoozedCount} · 全部放回
          </button>
        )}
      </div>

      {queueMode ? (
        <DecisionQueue
          items={shown}
          index={Math.min(cursor, Math.max(0, shown.length - 1))}
          onIndexChange={setCursor}
          onDone={(m) => markWithUndo(m, "done")}
          onSnooze={(m) => markWithUndo(m, "snoozed")}
          onNote={onNote}
          enterEnabled={keyboard}
          generatedAt={generatedAt}
          links={links}
          onOpenWorkItem={onOpenWorkItem}
          onOpenBoardCard={onOpenBoardCard}
          clearedHint={handledCount > 0 ? "本轮清空了 ✓" : "此刻无需你处理 ✓"}
        />
      ) : shown.length === 0 && collapsedCount === 0 ? (
        // 空态是好消息,不是错误(§6)
        <EmptyState
          tone="good"
          title={handledCount > 0 ? "甲板已清空，本轮看完了" : "此刻无需你处理"}
          hint={
            lens !== "all" || filter !== "all"
              ? "当前带着镜头看 —— 切回「全部」看看其他档里有没有"
              : undefined
          }
        />
      ) : (
        <div className="grid max-w-[980px] gap-2">
          {shown.map((m, i) => (
            <MessageCard
              key={m.id}
              item={m}
              selected={keyboard && keyboardActive && i === cursor}
              onDone={() => markWithUndo(m, "done")}
              onSnooze={() => markWithUndo(m, "snoozed")}
              onNote={onNote && m.origin?.kind === "project" ? () => onNote(m) : undefined}
              workItem={links?.byMessage.get(m.id)}
              onOpenWorkItem={onOpenWorkItem}
            />
          ))}

          {collapsedCount > 0 && (
            <button
              type="button"
              onClick={() => setExpanded(true)}
              className="flex min-h-[42px] items-center justify-between gap-3 rounded-[10px] border border-dashed px-3"
              style={{ borderColor: "var(--line2)", color: "var(--muted)" }}
            >
              <span>还有 {collapsedCount} 条较低优先级</span>
              <span aria-hidden>→</span>
            </button>
          )}
        </div>
      )}
    </section>
  );
}
