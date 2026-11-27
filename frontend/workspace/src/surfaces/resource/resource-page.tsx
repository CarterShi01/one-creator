import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { OcAction } from "@oc/contract/actions";
import { actionKindOf, actionVariants, actorLabel, availableActions, freshPaths, ribbonGroups, ribbonSentence, useAfterPrimary, whenLabel } from "@/query";
import type { ActionTarget, ActivityEntry, ResourceModule } from "@/query";
import { getPlatformBridge } from "@/platform/runtime";
import { Dialog, Skeleton } from "@/ui/primitives";
import { IdentityBand } from "@/ui/patterns";
import { BUILTIN_DIRECT_ACTIONS, registerDirectActions, runDirectAction } from "./direct-actions";
import type { ConfirmRequest, DirectActionContext } from "./direct-actions";
import { ResourcePageContext, type ResourcePageState } from "./resource-context";
import { useActivity, useReview, useRibbon } from "./resource-data";
import { ResourceExplorer, type ExplorerSpec } from "./explorer";
import { ReviewCard } from "./review-rail";
import { CopyFailure, CopyToast, NoticeStrip, Ribbon, type CopyNotice, type RibbonPress } from "./ribbon";
import { noteVisit } from "./collection-memory";
import { useWorkspaceUiApi } from "@/state/workspace-ui/WorkspaceUiProvider";
import "./resource.css";

/** The last copy on this page; a receipt after it is labelled with the action. */
interface LastCopy { readonly ref: string; readonly title: string; readonly object: string; readonly at: string }

export interface AgentActionInputField {
  readonly name: string;
  readonly label: string;
  readonly initialValue?: string;
  readonly placeholder?: string;
  readonly options?: readonly { readonly value: string; readonly label: string }[];
}

export interface AgentActionInput {
  readonly title: string;
  readonly description: string;
  readonly submitLabel: string;
  readonly fields: readonly AgentActionInputField[];
}

function objectKey(target?: ActionTarget): string {
  return target ? `${target.kind}:${target.id}` : "";
}

function ActivityRows({ entries, self, lastCopy }: {
  readonly entries: readonly ActivityEntry[]; readonly self: string; readonly lastCopy: LastCopy | null;
}) {
  const receipts = entries.filter((entry) => entry.receipt);
  const rest = entries.filter((entry) => !entry.receipt);
  const newest = receipts[0];
  const action = newest && lastCopy && newest.at >= lastCopy.at
    && newest.objects.some((object) => `${object.kind}:${object.id}` === lastCopy.object) ? lastCopy.title : "";
  return <>
    {newest ? <article className="oc-resource-receipt" aria-label="回执">
      <header><span className="oc-resource-dot" data-tone="positive" aria-hidden />
        <span>Agent · {whenLabel(newest.at)}{action ? ` · ${action}` : ""}</span></header>
      <strong>{receipts.length > 1 ? `改了 ${receipts.length} 处` : newest.summary}</strong>
      {receipts.length > 1 ? <ul>{receipts.slice(0, 8).map((entry) => <li key={entry.key}>{entry.summary}</li>)}</ul> : null}
    </article> : null}
    {rest.length ? <ol className="oc-resource-activity">{rest.slice(0, 30).map((entry) => {
      const who = actorLabel(entry.actor, self);
      return <li key={entry.key} data-actor={who === "你" ? "self" : "other"}>
        <span className="oc-resource-activity__what"><strong>{who}</strong> {entry.summary}</span>
        <time className="oc-resource-activity__when">{whenLabel(entry.at)}</time>
      </li>;
    })}</ol> : null}
  </>;
}

function AgentActionInputForm({ spec, onSubmit, onCancel }: {
  readonly spec: AgentActionInput;
  readonly onSubmit: (values: Readonly<Record<string, string>>) => void;
  readonly onCancel: () => void;
}) {
  const [values, setValues] = useState<Readonly<Record<string, string>>>(() => Object.fromEntries(
    spec.fields.map((field) => [field.name, field.initialValue ?? ""]),
  ));
  const complete = spec.fields.every((field) => values[field.name]?.trim());
  return <form className="oc-resource-action-input" onSubmit={(event) => {
    event.preventDefault();
    if (!complete) return;
    onSubmit(Object.fromEntries(Object.entries(values).map(([name, value]) => [name, value.trim()])));
  }}>
    <p>{spec.description}</p>
    {spec.fields.map((field, index) => <label key={field.name}>{field.label}
      {field.options?.length ? <select value={values[field.name] ?? ""} autoFocus={index === 0}
        onChange={(event) => setValues((current) => ({ ...current, [field.name]: event.target.value }))}>
        <option value="">请选择</option>{field.options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
      </select> : <input value={values[field.name] ?? ""} placeholder={field.placeholder} autoFocus={index === 0}
        onChange={(event) => setValues((current) => ({ ...current, [field.name]: event.target.value }))} />}
    </label>)}
    <div className="oc-resource-dialog__actions"><button type="submit" className="primary" disabled={!complete}>{spec.submitLabel}</button>
      <button type="button" onClick={onCancel}>取消</button></div>
  </form>;
}

/**
 * The template every resource page uses (resource-experience spec 4):
 *
 *   ribbon: New | Use | Organize | Review | view area
 *   collection state:  card wall or board          | right rail
 *   detail state:      explorer | object            | right rail
 *
 * Two states, not four page kinds. Without a selection the collection fills
 * the middle; opening an object turns the left column into the explorer (a
 * back arrow to the collection, a search, the tree) and opens the object
 * beside it. The ribbon always shows the actions of what is selected: the
 * collection, or the open object. It does not say so in words.
 *
 * Rules every page on this template keeps:
 * - A write that cannot be undone (archive, stop, remove, disconnect, delete)
 *   asks first: its handler uses `confirmAndCall` with a `confirm` that names
 *   the object and says what is lost; reversible writes act at once.
 * - A page never hides a button itself: it reports the selected object's facts
 *   (`facts`) and the catalog's `requires` decides (spec 9.6).
 * - Waiting and failure are shown, never silent: a read in flight shows its
 *   pending line, an empty read shows `ResourceEmpty` with the next step, a
 *   failed read shows a `role="alert"` line with the server's message and keeps
 *   whatever was already on screen; a failed direct action reports through
 *   `context.notify(text, true)`.
 * - Task status words come from `TASK_STATUS_LABEL` (@oc/contract/task); the
 *   unattended run on a person's computer is called 托管 everywhere on 工作.
 */
export function ResourcePage({ module, target, selection, actionInputs, facts, heading, view, bar, collection, explorer, object, onNavigate, label, primaryPending = false }: {
  readonly module: ResourceModule;
  /** The selected object; absent on the collection. */
  readonly target?: ActionTarget | undefined;
  /** What the ribbon acts on: 「全部项目」, or the selected object's name. */
  /** A bounded secondary selection used by one action; it never replaces the route target. */
  readonly selection?: { readonly label: string; readonly sentenceValue: string } | undefined;
  /** Declarative fields for Agent actions whose copied sentence needs complete parameters. */
  readonly actionInputs?: Readonly<Record<string, AgentActionInput>> | undefined;
  /**
   * The conditions that hold for the selected object (`ACTION_CONDITIONS`);
   * undefined while it is still being read.
   */
  readonly facts?: ReadonlySet<string> | undefined;
  /** The page's name (the breadcrumb already shows it) and its one-line summary for the top bar. */
  readonly heading?: { readonly title: string; readonly summary?: ReactNode };
  /** Filters of the collection: they sit in the main region's bar, at its right end. */
  readonly view?: ReactNode;
  /**
   * The main region's bar: what is open, and the switches that belong to it
   * alone (e.g. 详情 | 依赖图). The tree has its own bar (返回 + 查找); the rail
   * has none: it is two halves, 改动记录 above 等你决定.
   */
  readonly bar?: ReactNode;
  /** The first screen: a card wall or a board. Shown while there is no explorer. */
  readonly collection?: ReactNode;
  /** The detail state's left column; its presence is what makes the page a detail. */
  readonly explorer?: ExplorerSpec | undefined;
  /** The opened object, beside the explorer. */
  readonly object?: ReactNode;
  readonly onNavigate: (href: string) => void;
  /** Accessible name of the page, e.g. 「项目」. */
  readonly label: string;
  /**
   * The page's own first read has not answered yet. The ribbon, Review and
   * Activity reads wait for it (or a short ceiling), so a first open asks the
   * server for what the page shows before what its rails show.
   */
  readonly primaryPending?: boolean;
}) {
  // Entering a module afresh forgets where its first screen was left (spec 4.3); moving between its
  // collection and its details keeps it. Done once, before any grid reads its memory.
  const ui = useWorkspaceUiApi();
  useState(() => { if (noteVisit(module)) ui?.getState().forgetCollections(`${module}:`); return true; });
  const ready = useAfterPrimary(!primaryPending);
  const ribbon = useRibbon(module, target, ready);
  const review = useReview(module, target, ready);
  const activity = useActivity(module, target, ready);
  const [copied, setCopied] = useState<CopyNotice | null>(null);
  const [pressed, setPressed] = useState<RibbonPress | null>(null);
  const [notice, setNotice] = useState<{ readonly text: string; readonly failed: boolean } | null>(null);
  const [lastCopy, setLastCopy] = useState<LastCopy | null>(null);
  const [confirming, setConfirming] = useState<(ConfirmRequest & { readonly resolve: (value: boolean) => void }) | null>(null);
  const [form, setForm] = useState<{ readonly title: string; readonly render: (close: () => void) => ReactNode } | null>(null);
  const [actionInput, setActionInput] = useState<{ readonly action: OcAction; readonly variant?: string; readonly spec: AgentActionInput } | null>(null);
  const reviewRef = useRef<HTMLElement>(null), activityRef = useRef<HTMLElement>(null);
  const selectionValue = selection?.sentenceValue;

  useEffect(() => registerDirectActions("resource-template", BUILTIN_DIRECT_ACTIONS), []);
  // A new selection starts clean.
  useEffect(() => { setCopied(null); setNotice(null); setPressed(null); setActionInput(null); }, [module, target?.kind, target?.id]);
  // A successful copy says so for a while and then gets out of the way; a failed one waits to be closed.
  useEffect(() => {
    if (!copied || copied.failed) return;
    const timer = window.setTimeout(() => { setCopied(null); setPressed(null); }, 8000);
    return () => window.clearTimeout(timer);
  }, [copied]);
  useEffect(() => {
    if (!notice || notice.failed) return;
    const timer = window.setTimeout(() => setNotice(null), 6000);
    return () => window.clearTimeout(timer);
  }, [notice]);

  // Availability: the catalog's conditions against the facts the page reports.
  const shown = useMemo(() => availableActions(ribbon.actions, target ? facts : new Set()), [ribbon.actions, target, facts]);
  const groups = useMemo(() => ribbonGroups(shown.map((row) => row.action)), [shown]);
  const availability = useMemo(() => new Map(shown.map((row) => [row.action.ref, row.availability] as const)), [shown]);

  const copy = useCallback((action: OcAction, variant?: string, input: Readonly<Record<string, string>> = {}) => {
    let sentence: string;
    try {
      sentence = ribbonSentence(action, target, variant, {
        ...(selectionValue ? { selection: selectionValue } : {}), ...input,
      });
    } catch (error) {
      setNotice({ text: error instanceof Error && error.message ? error.message : "动作参数不完整。", failed: true });
      return;
    }
    const way = variant ? actionVariants(action).find((item) => item.name === variant) : undefined;
    const label = way && actionVariants(action)[0]?.name !== way.name ? `${action.title} · ${way.title}` : action.title;
    setNotice(null);
    setPressed({ ref: action.ref, variant });
    void getPlatformBridge().copyText(sentence).then(
      () => {
        setCopied({ ref: action.ref, label, sentence, failed: false });
        setLastCopy({ ref: action.ref, title: label, object: objectKey(target), at: new Date().toISOString() });
      },
      () => setCopied({ ref: action.ref, label, sentence, failed: true }),
    );
  }, [target, selectionValue]);

  const context = useMemo<DirectActionContext>(() => ({
    module, target, navigate: onNavigate,
    confirm: (request) => new Promise<boolean>((resolve) => setConfirming({ ...request, resolve })),
    open: (title, render) => setForm({ title, render }),
    notify: (text, failed = false) => { setCopied(null); setNotice({ text, failed }); },
  }), [module, target, onNavigate]);

  const run = useCallback((action: OcAction, variant?: string) => {
    if (availability.get(action.ref)?.state === "disabled") return;
    if (actionKindOf(action) === "agent") {
      const spec = actionInputs?.[action.ref];
      if (spec) { setActionInput({ action, ...(variant ? { variant } : {}), spec }); return; }
      copy(action, variant); return;
    }
    setCopied(null); setPressed(null);
    void runDirectAction(action.command ?? "", context).catch((error: unknown) =>
      setNotice({ text: error instanceof Error && error.message ? error.message : "没有完成，请稍后重试。", failed: true }));
  }, [copy, context, availability, actionInputs]);

  const focusRail = useCallback((section: "review" | "activity") => {
    const node = section === "review" ? reviewRef.current : activityRef.current;
    node?.scrollIntoView({ block: "start", behavior: "smooth" });
    node?.focus({ preventScroll: true });
  }, []);

  const state = useMemo<ResourcePageState>(() => ({
    module, target, run, focusRail, fresh: freshPaths(activity.entries),
    review: review.items, activity: activity.entries,
  }), [module, target, run, focusRail, activity.entries, review.items]);

  const closeConfirm = (value: boolean) => { confirming?.resolve(value); setConfirming(null); };
  const detail = Boolean(explorer);

  return <ResourcePageContext.Provider value={state}>
    <div className="oc-resource-page" data-module={module} data-detail={detail} aria-label={label} role="region">
      {heading ? <IdentityBand title={heading.title} meta={heading.summary} /> : null}
      <div className="oc-resource-page__ribbon">
        <Ribbon groups={groups} availability={availability} target={target} compact={!detail}
          reviewCount={review.pending && !review.items.length ? null : review.items.length}
          pressed={pressed} onRun={run} onFocusRail={focusRail} />
        {/* Notes float over the page under the ribbon; they never push the content down. */}
        {copied ? copied.failed
          ? <CopyFailure notice={copied} onClose={() => { setCopied(null); setPressed(null); }}
            onRetry={() => { const action = ribbon.actions.find((item) => item.ref === copied.ref); if (action) copy(action, pressed?.variant); }} />
          : <CopyToast notice={copied} onClose={() => { setCopied(null); setPressed(null); }} /> : null}
        {notice ? <NoticeStrip text={notice.text} failed={notice.failed} onClose={() => setNotice(null)} /> : null}
      </div>
      <div className="oc-resource-page__body">
        {detail
          ? <>
            <ResourceExplorer spec={explorer!} onNavigate={onNavigate} />
            <div className="oc-resource-page__object">
              {bar ? <div className="oc-region-bar" data-region="object">{bar}</div> : null}
              {object}
            </div>
          </>
          : <div className="oc-resource-page__collection">
            {bar || view ? <div className="oc-region-bar" data-region="collection">{bar}<span className="oc-region-bar__grow" />{view}</div> : null}
            {collection}
          </div>}
        <aside className="oc-resource-page__rail" aria-label="改动记录与待决定">
          <section ref={activityRef} tabIndex={-1} aria-labelledby="oc-resource-activity-title">
            <h2 id="oc-resource-activity-title">改动记录</h2>
            {activity.failed ? <p role="alert" className="oc-resource-muted">改动记录暂时读不到。</p>
              : activity.entries.length ? <ActivityRows entries={activity.entries} self={activity.self} lastCopy={lastCopy} />
              : activity.pending ? <Skeleton variant="lines" rows={3} label="正在读取改动记录" /> : <p className="oc-resource-muted">还没有改动记录。</p>}
          </section>
          <section ref={reviewRef} tabIndex={-1} aria-labelledby="oc-resource-review-title">
            <h2 id="oc-resource-review-title">等你决定 {review.pending && !review.items.length ? null : <span className="oc-resource-page__count" data-zero={!review.items.length || undefined}>{review.items.length}</span>}</h2>
            {review.failed ? <p role="alert" className="oc-resource-muted">待决定的内容暂时读不到。</p>
              : review.items.length ? review.items.map((item) => <ReviewCard key={item.key} item={item} />)
              : review.pending ? <Skeleton variant="lines" rows={2} label="正在读取待决定的内容" /> : <p className="oc-resource-muted">现在没有等你决定的改动。</p>}
          </section>
        </aside>
      </div>
      {confirming ? <Dialog open title={confirming.title} role="alertdialog" className="oc-resource-dialog"
        onOpenChange={(open) => { if (!open) closeConfirm(false); }}>
        <h2>{confirming.title}</h2><p>{confirming.body}</p>
        <div className="oc-resource-dialog__actions">
          <button type="button" className={confirming.danger ? "danger" : "primary"} onClick={() => closeConfirm(true)}>{confirming.confirmLabel ?? "确定"}</button>
          <button type="button" onClick={() => closeConfirm(false)}>取消</button>
        </div>
      </Dialog> : null}
      {form ? <Dialog open title={form.title} className="oc-resource-dialog" onOpenChange={(open) => { if (!open) setForm(null); }}>
        <h2>{form.title}</h2>{form.render(() => setForm(null))}
      </Dialog> : null}
      {actionInput ? <Dialog open title={actionInput.spec.title} className="oc-resource-dialog" onOpenChange={(open) => { if (!open) setActionInput(null); }}>
        <h2>{actionInput.spec.title}</h2><AgentActionInputForm spec={actionInput.spec} onCancel={() => setActionInput(null)} onSubmit={(values) => {
          copy(actionInput.action, actionInput.variant, values); setActionInput(null);
        }} />
      </Dialog> : null}
    </div>
  </ResourcePageContext.Provider>;
}
