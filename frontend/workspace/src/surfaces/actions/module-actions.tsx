import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ActionModule, OcAction } from "@oc/contract/actions";
import { actionSentence, actionsFor, actionsQueries } from "@/query";
import type { ActionTarget } from "@/query";
import { getPlatformBridge } from "@/platform/runtime";
import { Popover } from "@/ui/primitives";
import "./module-actions.css";

/**
 * Retired by the ribbon of the resource page (`surfaces/resource`); kept only
 * until S6 moves the last caller onto the template.
 *
 * Buttons that hand work to the person's own Agent.
 *
 * OC performs nothing here: a button copies one sentence, and the person says
 * it to their Agent. Nothing is shown when the server offers no action for this
 * page, so an older server simply has no buttons.
 */
export function ModuleActions({ module, target, inline = false }: {
  readonly module: ActionModule;
  readonly target?: ActionTarget;
  /** In a narrow column the sentence takes its own row; in a page header it floats below the buttons. */
  readonly inline?: boolean;
}) {
  const query = useQuery(actionsQueries.all());
  const [copied, setCopied] = useState<{ readonly ref: string; readonly sentence: string; readonly failed: boolean } | null>(null);
  const actions = actionsFor(query.data?.actions ?? [], module, target);
  if (!actions.length) return null;
  const copy = (action: OcAction) => {
    const sentence = actionSentence(action, target);
    void getPlatformBridge().copyText(sentence).then(
      () => setCopied({ ref: action.ref, sentence, failed: false }),
      () => setCopied({ ref: action.ref, sentence, failed: true }),
    );
  };
  const buttons = <div className="oc-module-actions__buttons" role="group" aria-label="交给 Agent 做">
      <span className="oc-module-actions__label">交给 Agent</span>
      {actions.map((action) => <button key={action.ref} type="button" className="oc-module-actions__button"
        data-action={action.ref} aria-pressed={copied?.ref === action.ref}
        title={actionSentence(action, target)} onClick={() => copy(action)}>{action.title}</button>)}
    </div>;
  const confirmation = copied ? <>
      <p role="status">{copied.failed ? "没能自动复制，请手动复制这句话，发给你的 Agent：" : "已复制。把这句话发给你的 Agent："}</p>
      <code>{copied.sentence}</code>
      <button type="button" className="quiet" onClick={() => setCopied(null)}>收起</button>
    </> : null;
  return <div className="oc-module-actions" data-module={module} data-layout={inline ? "inline" : "floating"}>
    {inline ? <>{buttons}{copied ? <div className="oc-module-actions__copied" data-failed={copied.failed}>{confirmation}</div> : null}</>
      : <Popover anchor={buttons} open={Boolean(copied)} onOpenChange={(open) => { if (!open) setCopied(null); }} label="交给 Agent" className="oc-module-actions__copied">{confirmation}</Popover>}
  </div>;
}
