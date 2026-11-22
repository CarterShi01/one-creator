import type { ActionModule, ActionTargetKind, OcAction } from "@oc/contract/actions";

/** The resource a page is showing, as a person and an Agent can both read it. */
export interface ActionTarget {
  readonly kind: Exclude<ActionTargetKind, "">;
  /** Stable identifier the Agent looks the resource up by. */
  readonly id: string;
  readonly title?: string;
}

/** `标题（标识）`, or just the identifier when the title adds nothing. */
export function actionTargetLabel(target: ActionTarget): string {
  const title = (target.title ?? "").replace(/[「」\r\n]/g, " ").trim();
  return title && title !== target.id ? `${title}（${target.id}）` : target.id;
}

/** Actions that fit this page: the module's own, plus those for the selected resource. */
export function actionsFor(actions: readonly OcAction[], module: ActionModule,
                           target?: ActionTarget): readonly OcAction[] {
  // Only Agent actions copy a sentence; direct actions belong to the ribbon.
  return actions.filter((action) => action.module === module && (action.kind ?? "agent") === "agent"
    && (target ? action.target === target.kind : action.target === ""));
}

/** The exact line a person says to their Agent. */
export function actionSentence(action: OcAction, target?: ActionTarget): string {
  if (!action.target) return action.sentence;
  if (!target || target.kind !== action.target) throw new Error(`${action.ref} needs a ${action.target}`);
  return action.sentence.replaceAll("{target}", actionTargetLabel(target));
}
