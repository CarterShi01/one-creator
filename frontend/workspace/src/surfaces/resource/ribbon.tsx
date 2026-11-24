import { useEffect, useRef } from "react";
import type { OcAction } from "@oc/contract/actions";
import { actionCommandDetail, actionCommandId, actionIcon, actionKindOf, ribbonSentence } from "@/query";
import type { ActionTarget, RibbonGroup } from "@/query";
import { registerCommands } from "@/app/commands";
import { HoverCard } from "@/ui/primitives";
import { ActionIcon } from "@/ui/enterprise";

/** Hover card: the command, its hint, and for an Agent action the exact sentence. */
function ActionCard({ action, target }: { readonly action: OcAction; readonly target?: ActionTarget | undefined }) {
  const sentence = ribbonSentence(action, target);
  return <div className="oc-resource-card">
    <strong>{action.title}</strong>
    {action.hint ? <p>{action.hint}</p> : null}
    {sentence ? <><q>{sentence}</q><small>点击复制 · 粘贴到你的任意 Agent 里发送</small></> : <small>点击直接执行</small>}
  </div>;
}

/**
 * The ribbon: the selection's actions in New / Use / Organize / Review.
 * Agent actions carry the teal dot; direct actions do not. Review always ends
 * with 待决定 and 改动记录, which bring the right rail into view.
 */
export function Ribbon({ groups, target, scope, reviewCount, active, onRun, onFocusRail }: {
  readonly groups: readonly RibbonGroup[];
  readonly target?: ActionTarget | undefined;
  readonly scope: string;
  readonly reviewCount: number;
  /** The action whose sentence was just copied, shown pressed. */
  readonly active: string;
  readonly onRun: (action: OcAction) => void;
  readonly onFocusRail: (section: "review" | "activity") => void;
}) {
  const actions = groups.flatMap((group) => group.actions);
  const signature = actions.map((action) => action.ref).join(",");
  const latest = useRef(onRun);
  latest.current = onRun;
  // The palette finds every action of the current selection; Enter does what a click does.
  useEffect(() => registerCommands("resource-actions", actions.map((action) => ({
    id: actionCommandId(action), label: action.title, group: "surface" as const,
    detail: actionCommandDetail(action), run: () => latest.current(action),
  }))), [signature, target?.kind, target?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  return <div className="oc-resource-ribbon" role="group" aria-label="功能区">
    {groups.map((group) => <section key={group.group} className="oc-resource-ribbon__group" aria-label={group.label}>
      <div className="oc-resource-ribbon__commands">
        {group.actions.map((action) => <HoverCard key={action.ref} content={<ActionCard action={action} target={target} />}>
          <button type="button" className="oc-resource-ribbon__command" data-action={action.ref}
            data-kind={actionKindOf(action)} aria-pressed={active === action.ref} onClick={() => onRun(action)}>
            <span className="oc-resource-ribbon__icon" aria-hidden><ActionIcon name={actionIcon(action)} /></span>
            <span>{action.title}</span>
            {actionKindOf(action) === "agent" ? <span className="oc-visually-hidden">（复制给 Agent）</span> : null}
          </button>
        </HoverCard>)}
        {group.group === "review" ? <>
          <button type="button" className="oc-resource-ribbon__command" data-kind="direct" onClick={() => onFocusRail("review")}>
            <span className="oc-resource-ribbon__icon" aria-hidden>✓</span>
            {reviewCount ? <span className="oc-resource-ribbon__count">{reviewCount}<span className="oc-visually-hidden"> 项</span></span> : null}
            <span>待决定</span>
          </button>
          <button type="button" className="oc-resource-ribbon__command" data-kind="direct" onClick={() => onFocusRail("activity")}>
            <span className="oc-resource-ribbon__icon" aria-hidden>↺</span><span>改动记录</span>
          </button>
        </> : null}
      </div>
      <span className="oc-resource-ribbon__label" aria-hidden>{group.label}</span>
    </section>)}
    <div className="oc-resource-ribbon__aside">
      <span>范围 <strong className="oc-resource-ribbon__scope">{scope}</strong></span>
      <span className="oc-resource-ribbon__legend"><i data-kind="agent" />复制一句话给 Agent<i data-kind="direct" />直接执行</span>
    </div>
  </div>;
}

/** The strip under the ribbon after a click. */
export interface CopyNotice {
  readonly ref: string;
  readonly sentence: string;
  readonly failed: boolean;
}

export function CopyStrip({ notice, onCopyAgain, onClose }: {
  readonly notice: CopyNotice;
  readonly onCopyAgain: () => void;
  readonly onClose: () => void;
}) {
  return <div className="oc-resource-strip" role="status" data-failed={notice.failed}>
    <strong>{notice.failed ? "没能自动复制" : "已复制 ✓"}</strong>
    <code>{notice.sentence}</code>
    <span>{notice.failed ? "请手动选中上面这句话复制，再粘贴到你的任意 Agent 里发送。" : "粘贴到你的任意 Agent 里发送，做完后右侧会出现回执。"}</span>
    <button type="button" onClick={onCopyAgain}>{notice.failed ? "再试一次" : "再复制一次"}</button>
    <button type="button" className="quiet" aria-label="关闭提示" onClick={onClose}>✕</button>
  </div>;
}

/** A plain message under the ribbon (a direct action's result). */
export function NoticeStrip({ text, failed, onClose }: {
  readonly text: string; readonly failed: boolean; readonly onClose: () => void;
}) {
  return <div className="oc-resource-strip" role={failed ? "alert" : "status"} data-failed={failed}>
    <span>{text}</span>
    <button type="button" className="quiet" aria-label="关闭提示" onClick={onClose}>✕</button>
  </div>;
}
