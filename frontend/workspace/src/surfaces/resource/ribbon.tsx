import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import type { OcAction } from "@oc/contract/actions";
import { actionCommandDetail, actionCommandId, actionIcon, actionKindOf, ribbonSentence } from "@/query";
import type { ActionTarget, RibbonGroup } from "@/query";
import { registerCommands } from "@/app/commands";
import { HoverCard, Menu } from "@/ui/primitives";
import { ActionIcon } from "@/ui/enterprise";

/** Desktop pointer: the sentence shows in a bar under the ribbon instead of inside the hover card. */
const FINE = "(hover: hover) and (pointer: fine) and (min-width: 768px)";
function subscribeFine(listener: () => void): () => void {
  const media = typeof window === "undefined" ? null : window.matchMedia?.(FINE);
  media?.addEventListener?.("change", listener);
  return () => media?.removeEventListener?.("change", listener);
}
const fineNow = () => typeof window !== "undefined" && window.matchMedia?.(FINE).matches === true;

/** Hover card: the command and its hint; on touch screens also the exact sentence. */
function ActionCard({ action, target, withSentence }: { readonly action: OcAction; readonly target?: ActionTarget | undefined; readonly withSentence: boolean }) {
  const sentence = withSentence ? ribbonSentence(action, target) : "";
  return <div className="oc-resource-card">
    <strong>{action.title}</strong>
    {action.hint ? <p>{action.hint}</p> : null}
    {sentence ? <><q>{sentence}</q><small>点击复制 · 粘贴到你的任意 Agent 里发送</small></>
      : actionKindOf(action) === "agent" ? <small>点击复制一句话给 Agent</small> : <small>点击直接执行</small>}
  </div>;
}

/**
 * How much the ribbon gives up when the window is narrow, in order:
 * 0 everything labelled; 1 direct operations show their icon only (the name
 * stays for screen readers and the hover card); 2 the last direct operations
 * of the longest groups move into that group's 更多; 3 the group names go;
 * 4 Agent actions show their icon only too; 5 the row scrolls. Agent actions
 * never fold away.
 */
interface Fit { readonly stage: 0 | 1 | 2 | 3 | 4 | 5; readonly hidden: ReadonlySet<string> }
const FULL: Fit = { stage: 0, hidden: new Set() };

export function Ribbon({ groups, target, scope, filters, reviewCount, active, onRun, onFocusRail, onPreview }: {
  readonly groups: readonly RibbonGroup[];
  /** Search and filters of the current view: the right end of the operations row. */
  readonly filters?: ReactNode;
  readonly target?: ActionTarget | undefined;
  readonly scope: string;
  readonly reviewCount: number;
  /** The action whose sentence was just copied, shown pressed. */
  readonly active: string;
  readonly onRun: (action: OcAction) => void;
  readonly onFocusRail: (section: "review" | "activity") => void;
  /** The Agent action under the pointer or focus (null when none), for the sentence bar. */
  readonly onPreview?: (action: OcAction | null) => void;
}) {
  const actions = groups.flatMap((group) => group.actions);
  const signature = actions.map((action) => action.ref).join(",");
  const latest = useRef(onRun);
  latest.current = onRun;
  const fine = useSyncExternalStore(subscribeFine, fineNow, () => false);
  // The palette finds every action of the current selection; Enter does what a click does.
  useEffect(() => registerCommands("resource-actions", actions.map((action) => ({
    id: actionCommandId(action), label: action.title, group: "surface" as const,
    detail: actionCommandDetail(action), run: () => latest.current(action),
  }))), [signature, target?.kind, target?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const bar = useRef<HTMLDivElement>(null);
  const [fit, setFit] = useState<Fit>(FULL);
  const [width, setWidth] = useState(0);
  const [fonts, setFonts] = useState(0);
  useEffect(() => {
    const element = bar.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.round(entry?.contentRect.width ?? 0)));
    observer.observe(element);
    // Names are measured in the real face; measure again whenever a face finishes loading.
    const loaded = () => setFonts((value) => value + 1);
    void document.fonts?.ready.then(loaded);
    document.fonts?.addEventListener?.("loadingdone", loaded);
    return () => { observer.disconnect(); document.fonts?.removeEventListener?.("loadingdone", loaded); };
  }, []);
  // What the fit was worked out for. When the width, the actions or the face change, start again from the full ribbon.
  const fitted = useRef("");
  const key = `${width}|${signature}|${fonts}`;
  useLayoutEffect(() => {
    const element = bar.current;
    if (!element || !width) return;
    if (fitted.current !== key) {
      fitted.current = key;
      if (fit !== FULL) { setFit(FULL); return; }
    }
    const overflow = element.scrollWidth - element.clientWidth;
    if (overflow <= 1 || fit.stage === 5) return;
    if (fit.stage === 0) { setFit({ stage: 1, hidden: new Set() }); return; }
    if (fit.stage >= 2) { setFit({ stage: (fit.stage + 1) as Fit["stage"], hidden: fit.hidden }); return; }
    // Icons alone still do not fit: hide direct operations from the end of the longest groups.
    const widthOf = (ref: string) => element.querySelector<HTMLElement>(`[data-action="${CSS.escape(ref)}"]`)?.offsetWidth ?? 0;
    const more = 34;
    const queues = groups.map((group) => group.actions.filter((action) => actionKindOf(action) === "direct").map((action) => action.ref));
    const counts = groups.map((group) => group.actions.length);
    const hidden = new Set<string>();
    const opened = new Set<number>();
    let freed = 0;
    while (freed < overflow) {
      let index = -1;
      for (let i = 0; i < queues.length; i += 1) if (queues[i]!.length && (index < 0 || counts[i]! > counts[index]!)) index = i;
      if (index < 0) break;
      const ref = queues[index]!.pop()!;
      hidden.add(ref);
      counts[index]! -= 1;
      freed += widthOf(ref) + 1;
      if (!opened.has(index)) { opened.add(index); freed -= more; }
    }
    setFit({ stage: 2, hidden });
  }, [fit, key]); // eslint-disable-line react-hooks/exhaustive-deps

  const preview = (action: OcAction | null) => { if (fine) onPreview?.(action); };
  const command = (action: OcAction) => {
    const kind = actionKindOf(action);
    const button = <button type="button" className="oc-resource-ribbon__command" data-action={action.ref}
      data-kind={kind} data-compact={(fit.stage > 0 && kind === "direct") || fit.stage >= 4 ? "true" : undefined}
      aria-pressed={active === action.ref} onClick={() => onRun(action)}
      onPointerEnter={() => preview(kind === "agent" ? action : null)} onPointerLeave={() => preview(null)}
      onFocus={() => preview(kind === "agent" ? action : null)} onBlur={() => preview(null)}>
      <span className="oc-resource-ribbon__icon" aria-hidden><ActionIcon name={actionIcon(action)} /></span>
      <span className="oc-resource-ribbon__text">{action.title}</span>
      {kind === "agent" ? <span className="oc-visually-hidden">（复制给 Agent）</span> : null}
    </button>;
    // On a desktop pointer an Agent action explains itself in the sentence bar; a card would cover it.
    return kind === "agent" && fine ? <span key={action.ref} className="oc-resource-ribbon__slot">{button}</span>
      : <HoverCard key={action.ref} content={<ActionCard action={action} target={target} withSentence={!fine} />}>{button}</HoverCard>;
  };
  return <div className="oc-resource-ribbon" role="group" aria-label="功能区" data-fit={fit.stage}>
    <div ref={bar} className="oc-resource-ribbon__bar">
      {groups.map((group) => {
        const shown = group.actions.filter((action) => !fit.hidden.has(action.ref));
        const folded = group.actions.filter((action) => fit.hidden.has(action.ref));
        return <section key={group.group} className="oc-resource-ribbon__group" aria-label={group.label}>
          <span className="oc-resource-ribbon__label" aria-hidden>{group.label}</span>
          {shown.map(command)}
          {folded.length ? <Menu label={`${group.label} 的更多操作`} items={folded.map((action) => ({ id: action.ref, label: action.title, onSelect: () => onRun(action) }))}
            trigger={<button type="button" className="oc-resource-ribbon__command oc-resource-ribbon__more" data-kind="direct" aria-label={`更多${group.label}操作`}>
              <span className="oc-resource-ribbon__icon" aria-hidden><ActionIcon name="ellipsis" /></span>
            </button>} /> : null}
          {group.group === "review" ? <>
            <button type="button" className="oc-resource-ribbon__command" data-kind="direct" data-compact={fit.stage >= 4 ? "true" : undefined} onClick={() => onFocusRail("review")}>
              <span className="oc-resource-ribbon__icon" aria-hidden><ActionIcon name="circle-check" /></span>
              <span className="oc-resource-ribbon__text">待决定</span>
              {reviewCount ? <span className="oc-resource-ribbon__count">{reviewCount}<span className="oc-visually-hidden"> 项</span></span> : null}
            </button>
            <button type="button" className="oc-resource-ribbon__command" data-kind="direct" data-compact={fit.stage >= 4 ? "true" : undefined} onClick={() => onFocusRail("activity")}>
              <span className="oc-resource-ribbon__icon" aria-hidden><ActionIcon name="history" /></span>
              <span className="oc-resource-ribbon__text">改动记录</span>
            </button>
          </> : null}
        </section>;
      })}
    </div>
    {/* With filters the scope is what they say; the chip would repeat it and take the commands' room. */}
    {filters ? <span className="oc-resource-ribbon__filters">{filters}</span> : null}
    {filters ? null : <span className="oc-resource-ribbon__scope" title={`这些操作作用于：${scope}`}><span className="oc-visually-hidden">范围：</span>{scope}</span>}
  </div>;
}

/** The bar under the ribbon: the sentence an Agent action will copy, then the result of a click. */
export interface CopyNotice {
  readonly ref: string;
  readonly sentence: string;
  readonly failed: boolean;
}

/** Before a click: what the Agent action under the pointer will copy. Never takes the pointer. */
export function SentencePreview({ action, target }: { readonly action: OcAction; readonly target?: ActionTarget | undefined }) {
  const sentence = ribbonSentence(action, target);
  if (!sentence) return null;
  return <div className="oc-resource-strip" data-preview="true" aria-hidden="true">
    <span className="oc-resource-strip__label">{action.title} · 点击会复制这句话</span>
    <code>{sentence}</code>
    <span className="oc-resource-strip__hint"><ActionIcon name="copy" size={13} />粘贴到你的任意 Agent 里发送</span>
  </div>;
}

export function CopyStrip({ notice, onCopyAgain, onClose }: {
  readonly notice: CopyNotice;
  readonly onCopyAgain: () => void;
  readonly onClose: () => void;
}) {
  return <div className="oc-resource-strip" role="status" data-failed={notice.failed}>
    <strong>{notice.failed ? "没能自动复制" : "已复制"}</strong>
    <code>{notice.sentence}</code>
    <span className="oc-resource-strip__hint">{notice.failed ? "请手动选中这句话复制，再粘贴到你的任意 Agent 里发送。" : "粘贴到你的任意 Agent 里发送，做完后右侧会出现回执。"}</span>
    <button type="button" className="quiet" onClick={onCopyAgain}>{notice.failed ? "再试一次" : "再复制一次"}</button>
    <button type="button" className="quiet oc-resource-strip__close" aria-label="关闭提示" onClick={onClose}>✕</button>
  </div>;
}

/** A plain message under the ribbon (a direct action's result). */
export function NoticeStrip({ text, failed, onClose }: {
  readonly text: string; readonly failed: boolean; readonly onClose: () => void;
}) {
  return <div className="oc-resource-strip" role={failed ? "alert" : "status"} data-failed={failed}>
    <span>{text}</span>
    <button type="button" className="quiet oc-resource-strip__close" aria-label="关闭提示" onClick={onClose}>✕</button>
  </div>;
}
