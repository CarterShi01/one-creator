import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { OcAction } from "@oc/contract/actions";
import { actionKindOf, actorLabel, freshPaths, ribbonSentence, useAfterPrimary, whenLabel } from "@/query";
import type { ActionTarget, ActivityEntry, ResourceModule } from "@/query";
import { getPlatformBridge } from "@/platform/runtime";
import { Dialog, Skeleton } from "@/ui/primitives";
import { IdentityBand } from "@/ui/patterns";
import { BUILTIN_DIRECT_ACTIONS, registerDirectActions, runDirectAction } from "./direct-actions";
import type { ConfirmRequest, DirectActionContext } from "./direct-actions";
import { ResourcePageContext, type ResourcePageState } from "./resource-context";
import { useActivity, useReview, useRibbon } from "./resource-data";
import { ReviewCard } from "./review-rail";
import { CopyStrip, NoticeStrip, Ribbon, SentencePreview, type CopyNotice } from "./ribbon";
import "./resource.css";

/** The last copy on this page; a receipt after it is labelled with the action. */
interface LastCopy { readonly ref: string; readonly title: string; readonly object: string; readonly at: string }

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

/**
 * The template every resource page uses (design 第四节):
 *
 *   ribbon (+ the strip after a click)
 *   collection | object | right rail (Review above, Activity below)
 *
 * Without a selection the collection fills the middle; with one, the
 * collection becomes a narrow column and the object opens in the middle. The
 * ribbon shows the selection's actions and nothing else.
 *
 * Rules every page on this template keeps (round two 07-8):
 * - A write that cannot be undone (archive, stop, remove, disconnect, delete)
 *   asks first: its handler uses `confirmAndCall` with a `confirm` that names
 *   the object and says what is lost; reversible writes act at once.
 * - Waiting and failure are shown, never silent: a read in flight shows its
 *   pending line, an empty read shows `ResourceEmpty` with the next step, a
 *   failed read shows a `role="alert"` line with the server's message and keeps
 *   whatever was already on screen; a failed direct action reports through
 *   `context.notify(text, true)`.
 * - Task status words come from `TASK_STATUS_LABEL` (@oc/contract/task); the
 *   unattended run on a person's computer is called 托管 everywhere on 工作.
 */
export function ResourcePage({ module, target, scope, heading, tabs, filters, collection, object, onNavigate, label, primaryPending = false }: {
  readonly module: ResourceModule;
  /** The selected object; absent on the collection. */
  readonly target?: ActionTarget | undefined;
  /** 范围 chip: 「全部项目」, or the selected object's name. */
  readonly scope: string;
  /** The page's name (the breadcrumb already shows it) and its one-line summary for the top bar. */
  readonly heading?: { readonly title: string; readonly summary?: ReactNode };
  /** Views of this page (only 工作 has them): the row above the operations. */
  readonly tabs?: ReactNode;
  /** Search and filters of the current view: the right end of the operations row. */
  readonly filters?: ReactNode;
  readonly collection: ReactNode;
  /** The opened object; rendered only while `target` is set. */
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
  const ready = useAfterPrimary(!primaryPending);
  const ribbon = useRibbon(module, target, ready);
  const review = useReview(module, target, ready);
  const activity = useActivity(module, target, ready);
  const [copied, setCopied] = useState<CopyNotice | null>(null);
  const [previewing, setPreviewing] = useState<OcAction | null>(null);
  const [notice, setNotice] = useState<{ readonly text: string; readonly failed: boolean } | null>(null);
  const [lastCopy, setLastCopy] = useState<LastCopy | null>(null);
  const [confirming, setConfirming] = useState<(ConfirmRequest & { readonly resolve: (value: boolean) => void }) | null>(null);
  const [form, setForm] = useState<{ readonly title: string; readonly render: (close: () => void) => ReactNode } | null>(null);
  const reviewRef = useRef<HTMLElement>(null), activityRef = useRef<HTMLElement>(null);

  useEffect(() => registerDirectActions("resource-template", BUILTIN_DIRECT_ACTIONS), []);
  // A new selection starts with a clean strip.
  useEffect(() => { setCopied(null); setNotice(null); setPreviewing(null); }, [module, target?.kind, target?.id]);
  // A successful copy says so for a while and then gets out of the way; a failed one waits to be closed.
  useEffect(() => {
    if (!copied || copied.failed) return;
    const timer = window.setTimeout(() => setCopied(null), 8000);
    return () => window.clearTimeout(timer);
  }, [copied]);

  const copy = useCallback((action: OcAction) => {
    const sentence = ribbonSentence(action, target);
    setNotice(null);
    void getPlatformBridge().copyText(sentence).then(
      () => {
        setCopied({ ref: action.ref, sentence, failed: false });
        setLastCopy({ ref: action.ref, title: action.title, object: objectKey(target), at: new Date().toISOString() });
      },
      () => setCopied({ ref: action.ref, sentence, failed: true }),
    );
  }, [target]);

  const context = useMemo<DirectActionContext>(() => ({
    module, target, navigate: onNavigate,
    confirm: (request) => new Promise<boolean>((resolve) => setConfirming({ ...request, resolve })),
    open: (title, render) => setForm({ title, render }),
    notify: (text, failed = false) => { setCopied(null); setNotice({ text, failed }); },
  }), [module, target, onNavigate]);

  const run = useCallback((action: OcAction) => {
    if (actionKindOf(action) === "agent") { copy(action); return; }
    setCopied(null);
    void runDirectAction(action.command ?? "", context).catch((error: unknown) =>
      setNotice({ text: error instanceof Error && error.message ? error.message : "没有完成，请稍后重试。", failed: true }));
  }, [copy, context]);

  const focusRail = useCallback((section: "review" | "activity") => {
    const node = section === "review" ? reviewRef.current : activityRef.current;
    node?.scrollIntoView({ block: "start", behavior: "smooth" });
    node?.focus({ preventScroll: true });
  }, []);

  const state = useMemo<ResourcePageState>(() => ({
    module, target, run, focusRail, fresh: freshPaths(activity.entries),
  }), [module, target, run, focusRail, activity.entries]);

  const closeConfirm = (value: boolean) => { confirming?.resolve(value); setConfirming(null); };
  const selected = Boolean(target);

  return <ResourcePageContext.Provider value={state}>
    <div className="oc-resource-page" data-module={module} data-selected={selected} aria-label={label} role="region">
      {heading ? <IdentityBand title={heading.title} meta={heading.summary} /> : null}
      {/* One page skeleton: tabs, then the operations row, then the content. */}
      {tabs ? <div className="oc-resource-page__tabs">{tabs}</div> : null}
      <Ribbon groups={ribbon.groups} target={target} scope={scope} filters={filters} reviewCount={review.items.length}
        active={copied && !copied.failed ? copied.ref : ""} onRun={run} onFocusRail={focusRail} onPreview={setPreviewing} />
      {/* The strips float over the page under the ribbon; they never push the content down. */}
      {previewing && !copied && !notice ? <SentencePreview action={previewing} target={target} /> : null}
      {copied ? <CopyStrip notice={copied} onClose={() => setCopied(null)}
        onCopyAgain={() => { const action = ribbon.actions.find((item) => item.ref === copied.ref); if (action) copy(action); }} /> : null}
      {notice ? <NoticeStrip text={notice.text} failed={notice.failed} onClose={() => setNotice(null)} /> : null}
      <div className="oc-resource-page__body">
        <div className="oc-resource-page__collection" data-narrow={selected}>
          {collection}
        </div>
        {selected ? <div className="oc-resource-page__object">{object}</div> : null}
        <aside className="oc-resource-page__rail" aria-label="待决定与改动记录">
          <section ref={reviewRef} tabIndex={-1} aria-labelledby="oc-resource-review-title">
            <h2 id="oc-resource-review-title">等你决定 {review.pending && !review.items.length ? null : <span className="oc-resource-page__count">{review.items.length}</span>}</h2>
            {review.failed ? <p role="alert" className="oc-resource-muted">待决定的内容暂时读不到。</p>
              : review.items.length ? review.items.map((item) => <ReviewCard key={item.key} item={item} />)
              : review.pending ? <Skeleton variant="lines" rows={2} label="正在读取待决定的内容" /> : <p className="oc-resource-muted">现在没有等你决定的改动。</p>}
          </section>
          <section ref={activityRef} tabIndex={-1} aria-labelledby="oc-resource-activity-title">
            <h2 id="oc-resource-activity-title">改动记录</h2>
            {activity.failed ? <p role="alert" className="oc-resource-muted">改动记录暂时读不到。</p>
              : activity.entries.length ? <ActivityRows entries={activity.entries} self={activity.self} lastCopy={lastCopy} />
              : activity.pending ? <Skeleton variant="lines" rows={3} label="正在读取改动记录" /> : <p className="oc-resource-muted">还没有改动记录。</p>}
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
    </div>
  </ResourcePageContext.Provider>;
}
