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
 * The primary split is actionability. Opening the deck asks not "where did
 * this come from" but "does this need me to act." The criterion lives in
 * attention.ts's actionability function.
 */
const LENSES: { key: Actionability | "all"; label: string; hint: string }[] = [
  { key: "all", label: "全部", hint: "不分档" },
  { key: "decide", label: "等我拍板", hint: "阻塞在你身上 —— 有就地可按的动作,或它定义上就拦着你" },
  { key: "know", label: "该我知道", hint: "系统在告诉你状态,现在不需要你动" },
  { key: "noise", label: "可忽略", hint: "severity=ok —— 存着,但不占你的带宽" },
];

/** The filter lens: a secondary filter, not the primary split — it filters
 only, never changing the ranking rule. */
const FILTERS: { key: MessageGroup | "all"; label: string }[] = [
  { key: "all", label: "全部来源" },
  { key: "decision", label: "决策" },
  { key: "digest", label: "早报" },
  { key: "workflow", label: "工作流" },
  { key: "infra", label: "基建" },
  { key: "cost", label: "成本" },
];

/** When visible items exceed this count, info + ok fold into a collapsed
 group; critical/high never fold. */
const VISIBLE_THRESHOLD = 12;

/**
 * The message deck is where the founder's eyes land first each day, so its
 * core verb is not "read" but "clear." Triage (handled / later) and the
 * keyboard flow exist so a single sitting can empty the deck; triage is only
 * a local read state and never writes truth.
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
  /** Written into a hand's briefing header. */
  generatedAt: string;
  /** Turned off by the shell whenever an overlay is open, avoiding key
  conflicts with an input field. */
  keyboard?: boolean;
  onNote?: (item: MessageItem) => void;
  /** The derived message-to-work-item pointer. */
  links?: MessageWorkItemLinks;
  onOpenWorkItem?: (taskId: string) => void;
  /** The landing action for a board reference in the decision queue,
  opening that card's drawer. */
  onOpenBoardCard?: (board: string, cardId: string) => void;
}) {
  // both the primary split (actionability) and the secondary filter
  // (origin) live in the address bar, so habits like "only what's blocked
  // on me" or "only infra" can be bookmarked. Named `act` rather than
  // `lens`, since the team channel already claims `lens` — the two
  // channels are different screens but share one query namespace, so a
  // param carries over across a channel switch; this is currently papered
  // over by falling back to "all" on an unrecognized value, which would
  // silently cross-wire two lenses if they ever happened to share a name
  const [lensRaw, setLensRaw] = useParam("act", { defaultValue: "all" });
  const lens = (LENSES.some((l) => l.key === lensRaw) ? lensRaw : "all") as Actionability | "all";
  const [filterRaw, setFilterRaw] = useParam("f", { defaultValue: "all" });
  const filter = (FILTERS.some((f) => f.key === filterRaw) ? filterRaw : "all") as
    | MessageGroup
    | "all";
  const [expanded, setExpanded] = useState(false);
  const [cursor, setCursor] = useState(0);
  /**
   * Dual queue/list mode. The default list gives a quick overview; switching
   * explicitly to queue handles one item at a time. The choice still lives
   * in the URL.
   */
  const [mode, setMode] = useParam("mode", { defaultValue: "list" });
  const queueMode = mode === "queue";
  /** Scope carried over from the run page: only messages pointing at one
  work item. The value is an opaque work item id. */
  const [workItemFilter, setWorkItemFilter] = useParam("wi");
  /**
   * The selection highlight appears only after the keyboard has been used.
   * Otherwise the first card would always carry a highlight on open, telling
   * a person "this is selected" when they never selected anything — pure
   * noise.
   */
  const [keyboardActive, setKeyboardActive] = useState(false);

  const triage = useTriage(messages);
  const toast = useToast();

  /**
   * Every triage action goes through here — the action and its undo must
   * happen in the same place.
   *
   * A card used to vanish instantly on dismiss, the only hint a small
   * counter incrementing in the filter bar, with undo hidden behind a key
   * nobody knew about. A destructive action, zero feedback, and undo
   * elsewhere adds up to a moment of panic on every accidental dismiss.
   *
   * The wording was also made honest: this marks "I'm done looking at it,"
   * not "I've handled it." Triage only writes local state and never changes
   * truth, so the UI must not use "handled" to impersonate an action it
   * never performed.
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

  // two lenses chained: actionability first (primary), origin second
  // (secondary). Both filter only, never changing the ranking. The
  // work-item pre-filter is outermost — it is scope carried over from the
  // run page, not a lens, and the two chip rows below should have their
  // counts follow it, or the numbers stop matching and nobody trusts them.
  //
  // arriving with a work-item scope bypasses triage: triage is everyday
  // bandwidth management ("I'm not looking at this today"), while arriving
  // scoped is a targeted query ("everything that has touched this"). The
  // latter must not be hidden by the former, or the count on the run page's
  // badge would stop matching what is shown here, and a badge that stops
  // matching is a badge nobody trusts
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
  // the title is read from the full pointer list, not the scoped one — even
  // if every matching message has been triaged away, it must still be
  // possible to tell which work item is being viewed
  const workItemTitle = workItemFilter
    ? [...(links?.byMessage.values() ?? [])].find((item) => item.id === workItemFilter)?.title
    : undefined;
  const filtered = useMemo(
    () => (filter === "all" ? byLens : byLens.filter((m) => m.group === filter)),
    [byLens, filter],
  );
  // the backend already pre-sorts by severity descending; sorting again
  // here is defensive — critical must always stay on top
  const sorted = useMemo(() => bySeverityDesc(filtered), [filtered]);

  const overflowing = sorted.length > VISIBLE_THRESHOLD;
  // queue mode never folds: it already shows one item at a time, and
  // hiding half of what remains would imply the rest do not exist
  const shown =
    !queueMode && overflowing && !expanded
      ? sorted.filter((m) => m.severity === "critical" || m.severity === "high")
      : sorted;
  const collapsedCount = sorted.length - shown.length;
  const handledCount = triage.doneCount + triage.snoozedCount;

  // dismissing an item should not lose the cursor — clamp it back to the
  // last item as the list shrinks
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
        the heading is a bare noun. It used to spell out the page's purpose
        plus a shortcut hint — the first half explaining something a person
        who clicked in from the left column already knows, the second
        turning the heading into a bulletin board for keybindings. Shortcuts
        now live in small kbd elements: recognizable at a glance to those
        who know them, and a caption would not teach them to those who don't.
      */}
      <div className="oc-page-head mb-3">
        <h2 className="oc-page-title">待你处理</h2>
        <div className="flex items-center gap-2">
          {triage.persistence === "error" && (
            <span className="oc-tag" role="status" style={{ color: "var(--warn)", borderColor: "var(--warn)" }}>
              阅读状态未同步
            </span>
          )}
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
        keyboard cursor movement used to be entirely silent to a screen
        reader — selection was carried by a border color alone. This
        announces "which item is current now"; a separate toast live region
        covers "what just happened." Kept apart because one is a position
        and the other an event, and merging them would interrupt each other.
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
          // counts are printed directly on the filter. A filter with no count
          // means a person only learns whether it's empty by clicking in —
          // six chips, six blind clicks. The numbers also answer "which
          // category is noisy today" for free.
          // counts follow the primary lens — otherwise selecting "waiting on
          // my decision" would leave an origin chip still showing the full
          // count while clicking it produces nothing, and a badge that
          // stops matching is a badge nobody trusts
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
            title="分诊是你的账号阅读状态,恢复不影响业务真相"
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
        // an empty state is good news, not an error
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
