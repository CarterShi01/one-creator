import { useCallback, useEffect } from "react";
import { ArrowRight, Check, Clock, ListChecks, PenLine, Terminal } from "lucide-react";
import { RefLink } from "./RefLink";
import { SeverityTag } from "./SeverityStripe";
import { toHandBrief } from "../command";
import { copyText, parseCockpitBoardAction } from "../refs";
import { SEVERITY_COLOR } from "../severity";
import { useToast } from "../toast";
import { useRefAction } from "../useRefAction";
import type { MessageWorkItemLinks } from "../message-links";
import type { MessageItem } from "../types";

/**
 * 决策队列 —— 甲板的第二形态,也是**更贴使命的那一个**。
 *
 * ## 为什么要有它
 * "消息甲板"是 inbox 模型,而 inbox 的宿命是清空焦虑:七张等权卡片摊开,
 * 人要先扫一遍、比一遍、排个序,才知道先动哪个 —— 那正是**把分诊工作又推回给人**。
 * 而 CLAUDE.md 写的是"压到 exception-first、一眼可决"。编译器不该把中间表示打印出来,
 * 它该编译完再交付。
 *
 * 队列模式一次只交付一条:一条 + 它的全部上下文 + 两三个动作。做完自动推下一条。
 * 决定的成本从"在七个里挑一个"降到"对这一个说是或否"。
 *
 * ## 为什么不直接取代列表
 * 列表回答"今天整体如何"(扫一眼就知道有几条硬门),队列回答"现在做哪个"。
 * 两个都是真需求。列表作为默认总览,队列则让需要逐条决策的人显式进入专注模式。
 */
export function DecisionQueue({
  items,
  index,
  onIndexChange,
  onDone,
  onSnooze,
  onNote,
  enterEnabled,
  generatedAt,
  clearedHint,
  links,
  onOpenWorkItem,
  onOpenBoardCard,
}: {
  items: MessageItem[];
  index: number;
  onIndexChange: (next: number) => void;
  onDone: (item: MessageItem) => void;
  onSnooze: (item: MessageItem) => void;
  onNote?: (item: MessageItem) => void;
  /** 有弹层打开时由 Shell 关掉,避免和输入框抢键。 */
  enterEnabled: boolean;
  /** 写进给手的简报抬头,让对面知道这份上下文有多新。 */
  generatedAt: string;
  /** 队列空掉时说的那句话 —— 空态是好消息,不是错误(§6)。 */
  clearedHint: string;
  /** 消息 → 工作项的派生指针(见 message-links.ts)。 */
  links?: MessageWorkItemLinks;
  onOpenWorkItem?: (taskId: string) => void;
  /** 打开某张卡的抽屉 —— `action_ref` 是 `cockpit://board/...` 时的落点。缺省则退回引用兜底。 */
  onOpenBoardCard?: (board: string, cardId: string) => void;
}) {
  const current = items[index];

  if (!current) {
    return (
      <div className="oc-queue-empty">
        <Check size={22} aria-hidden style={{ color: "var(--ok)" }} />
        <p className="m-0 font-medium" style={{ color: "var(--ink)" }}>
          {clearedHint}
        </p>
        <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
          下一次快照会在 10 分钟内推来;有新的硬门时这里会自己亮起来
        </p>
      </div>
    );
  }

  const total = items.length;
  const tone = SEVERITY_COLOR[current.severity];
  const workItem = links?.byMessage.get(current.id);

  return (
    <div className="oc-queue">
      {/* 进度条不是装饰:队列模式看不见"还剩几条",人就不知道自己在长跑还是短跑 */}
      <div className="oc-queue-progress" aria-hidden>
        <span style={{ width: `${(index / total) * 100}%`, background: tone.fg }} />
      </div>

      <div className="oc-queue-meta">
        <SeverityTag severity={current.severity} />
        <span className="mono" style={{ color: "var(--muted)" }}>
          第 {index + 1} / {total} 条
        </span>
        {current.origin && (
          <span className="oc-tag" style={{ borderColor: "var(--line2)" }}>
            {current.origin.label}
          </span>
        )}
        {/* origin 是归属,workItem 是落点 —— 两回事。队列模式一次只给一条,更需要知道它说的是哪件事 */}
        {workItem && onOpenWorkItem && (
          <button
            type="button"
            className="oc-tag oc-msg-badge"
            onClick={() => onOpenWorkItem(workItem.id)}
            title={`回到工作项继续处理:${workItem.title}`}
            aria-label={`回到工作项:${workItem.title}`}
          >
            <ListChecks size={11} aria-hidden />
            {workItem.title}
          </button>
        )}
      </div>

      <h2 className="oc-queue-title">{current.summary}</h2>

      {current.guide && (
        <p className="oc-queue-guide">{current.guide}</p>
      )}

      <div className="oc-queue-refs">
        <RefLink refItem={current.evidence_ref} />
        {/*
          ★ `cockpit://` 的动作引用**不进这一行**:这里是"拿去别处用的钥匙",
            而内部动作不是钥匙,是按钮 —— 它已经是下面 QueueActions 的一等动作。
            两处都出会让人以为有两件事可做。
        */}
        {current.action_ref && !parseCockpitBoardAction(current.action_ref.href) && (
          <RefLink refItem={current.action_ref} />
        )}
      </div>

      {current.actions && current.actions.length > 0 && (
        <p className="oc-controlplane" title="这条消息附带的动作说明(上游目前从不填充此字段)">
          <span className="oc-eyebrow flex-none">控制面</span>
          <span className="min-w-0">{current.actions.map((a) => a.label).join(" / ")}</span>
        </p>
      )}

      <QueueActions
        item={current}
        enterEnabled={enterEnabled}
        generatedAt={generatedAt}
        onDone={() => onDone(current)}
        onSnooze={() => onSnooze(current)}
        onNote={onNote && current.origin?.kind === "project" ? () => onNote(current) : undefined}
        onSkip={index + 1 < total ? () => onIndexChange(index + 1) : undefined}
        onOpenBoardCard={onOpenBoardCard}
      />
    </div>
  );
}

function QueueActions({
  item,
  enterEnabled,
  generatedAt,
  onDone,
  onSnooze,
  onNote,
  onSkip,
  onOpenBoardCard,
}: {
  item: MessageItem;
  enterEnabled: boolean;
  generatedAt: string;
  onDone: () => void;
  onSnooze: () => void;
  onNote?: () => void;
  onSkip?: () => void;
  onOpenBoardCard?: (board: string, cardId: string) => void;
}) {
  const target = item.action_ref ?? item.evidence_ref;
  const boardAction = item.action_ref ? parseCockpitBoardAction(item.action_ref.href) : null;
  const canAct = Boolean(boardAction && onOpenBoardCard);
  const { navigable, go: goRef } = useRefAction(target);
  const toast = useToast();

  /**
   * ★ 座舱内部动作优先于引用兜底(2026-08-03)。
   * `action_ref` 是 `cockpit://board/unblock?...` 时,一等动作就是**放行这张卡**,
   * 不是"取引用"。落到抽屉而不是在这里直接写:run-id 守卫、preview→确认、
   * 陈旧处理全在 `BoardCardDrawer` 里,在队列里再写一份必然与它漂移。
   */
  const actionBoard = boardAction?.board;
  const actionCardId = boardAction?.cardId;
  const go = useCallback(() => {
    if (canAct && actionBoard && actionCardId) {
      onOpenBoardCard!(actionBoard, actionCardId);
      return;
    }
    goRef();
  }, [actionBoard, actionCardId, canAct, goRef, onOpenBoardCard]);

  /**
   * Enter = 一等动作。它必须与那个按钮走**同一个 `go`** ——
   * 键盘与鼠标给出不同结果是控制台里最难查的一类不信任感。
   * 写在这里而不是父层:`go` 是局部的,提到父层就得再造一份。
   */
  useEffect(() => {
    if (!enterEnabled) return;
    function onKey(e: KeyboardEvent) {
      if (e.key !== "Enter" || e.metaKey || e.ctrlKey || e.altKey) return;
      const el = e.target as HTMLElement | null;
      // 焦点在输入框或任何按钮上时不抢 —— 那时 Enter 已经有主人
      if (el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "BUTTON" || el.tagName === "A" || el.isContentEditable)) return;
      e.preventDefault();
      go();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [enterEnabled, go]);

  return (
    <div className="oc-queue-actions">
      <button type="button" onClick={go} className="oc-queue-primary action-primary">
        {canAct ? "放行该卡" : navigable ? "去处理" : "取引用"}
        <kbd className="oc-kbd">↵</kbd>
      </button>

      <button type="button" onClick={onDone} className="oc-btn gap-1.5">
        <Check size={13} aria-hidden />
        收起
        <kbd className="oc-kbd">E</kbd>
      </button>

      <button type="button" onClick={onSnooze} className="oc-btn gap-1.5">
        <Clock size={13} aria-hidden />
        稍后
        <kbd className="oc-kbd">S</kbd>
      </button>

      {/*
        命令化指路:把这条压成一段能直接粘给手的简报。
        座舱在公网只读,能做的最大贡献就是把"你接下来要说的话"预先编译好。
      */}
      <button
        type="button"
        className="oc-btn gap-1.5"
        title="复制一段含证据与要求的简报,粘给 Claude Code / 另一台机就能开工"
        onClick={() => {
          void copyText(toHandBrief(item, generatedAt)).then((ok) =>
            toast(
              ok
                ? { message: "已备好指令 —— 粘给手即可开工", tone: "ok", key: "brief" }
                : { message: "复制失败 —— 浏览器拒绝了剪贴板", tone: "warn", key: "brief" },
            ),
          );
        }}
      >
        <Terminal size={13} aria-hidden />
        备好指令
      </button>

      {onNote && (
        <button type="button" onClick={onNote} className="oc-btn gap-1.5" title="把结论写进这个项目的记忆">
          <PenLine size={13} aria-hidden />
          记一条
        </button>
      )}

      {/* 跳过 ≠ 收起:跳过只是"这条先不决定",不写任何分诊状态 */}
      {onSkip && (
        <button type="button" onClick={onSkip} className="oc-btn ml-auto gap-1.5" title="先看下一条,不改这条的状态">
          下一条
          <ArrowRight size={13} aria-hidden />
          <kbd className="oc-kbd">J</kbd>
        </button>
      )}
    </div>
  );
}
