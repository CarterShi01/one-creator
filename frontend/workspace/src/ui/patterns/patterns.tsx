import { useLayoutEffect, useState, type MouseEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { VirtualList } from "../primitives/VirtualList";

export interface PageTabItem {
  readonly id: string;
  readonly label: string;
  readonly href: string;
  /** A number of things waiting for the person here, or "dot" for an unseen change. */
  readonly badge?: number | "dot" | undefined;
}

/**
 * One mark for "something here needs you": a count when things wait for the
 * person, a plain dot when an Agent changed something they have not looked at.
 * A healthy state renders nothing.
 */
export function AttentionMark({ waiting = 0, unseen = 0 }: { readonly waiting?: number | undefined; readonly unseen?: number | undefined }) {
  if (waiting > 0) return <span className="oc-attention-mark" data-kind="count" aria-label={`${waiting} 件事等你处理`}>{waiting > 99 ? "99+" : waiting}</span>;
  if (unseen > 0) return <span className="oc-attention-mark" data-kind="dot" role="img" aria-label="有你还没看过的改动" />;
  return null;
}

export function PageTabs({ items, current, label, onNavigate, level = "section" }: {
  readonly items: readonly PageTabItem[];
  readonly current: string;
  readonly label: string;
  readonly onNavigate: (href: string) => void;
  readonly level?: "domain" | "section" | "view";
}) {
  const follow = (event: MouseEvent<HTMLAnchorElement>, href: string) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    onNavigate(href);
  };
  return <nav className="oc-page-tabs" data-navigation-level={level} aria-label={label}><ul>{items.map((item) => <li key={item.id}>
    <a href={item.href} aria-current={item.id === current ? "page" : undefined} onClick={(event) => follow(event, item.href)}>{item.label}{item.badge === "dot" ? <AttentionMark unseen={1} /> : <AttentionMark waiting={item.badge} />}</a>
  </li>)}</ul></nav>;
}

/** A2: stable sections of the selected object. */
export function SectionNavigation(props: Parameters<typeof PageTabs>[0]) {
  return <PageTabs {...props} />;
}

/** A3: alternate views inside one object section. */
export function ViewNavigation(props: Parameters<typeof PageTabs>[0]) {
  return <PageTabs {...props} level="view" />;
}

export interface ViewSwitcherItem { readonly id: string; readonly label: string; readonly hint?: string; }
export function ViewSwitcher({ items, current, label, onSelect }: {
  readonly items: readonly ViewSwitcherItem[];
  readonly current: string;
  readonly label: string;
  readonly onSelect: (id: string) => void;
}) {
  return <div className="oc-view-switcher" role="group" aria-label={label}>{items.map((item) => <button type="button" key={item.id} aria-pressed={item.id === current} onClick={() => onSelect(item.id)} title={item.hint}>{item.label}</button>)}</div>;
}

export interface ContextTraceSegment {
  readonly id: string;
  readonly label: string;
  readonly value: string;
  readonly href?: string;
  readonly current?: boolean;
}

export function ContextTrace({ segments, label = "当前位置" }: { readonly segments: readonly ContextTraceSegment[]; readonly label?: string }) {
  return (
    <nav className="oc-context-trace" aria-label={label}>
      <ol>
        {segments.map((segment) => (
          <li key={segment.id} data-current={segment.current || undefined}>
            <span className="oc-context-trace__node" aria-hidden />
            <span className="oc-context-trace__label">{segment.label}</span>
            {segment.href && !segment.current
              ? <a href={segment.href}>{segment.value}</a>
              : <span aria-current={segment.current ? "page" : undefined}>{segment.value}</span>}
          </li>
        ))}
      </ol>
    </nav>
  );
}

/** Where the shell keeps the current page's one-line summary, right after its breadcrumb. */
export const PAGE_SUMMARY_SLOT = "oc-page-summary";

/**
 * The page's name and its one-line summary. A page has no title row of its own:
 * its name is the last part of the breadcrumb in the shell's top bar, so here it
 * is a heading for assistive technology and focus restoration only, and the
 * summary is shown after the breadcrumb. Where a shell has no such place (the
 * phone), the summary stays on the page.
 */
export function IdentityBand({
  title, meta, actions,
}: {
  /** Kept for callers; a page is named by its title, not by an English section label above it. */
  readonly eyebrow?: string;
  readonly title: string;
  readonly meta?: ReactNode;
  /** Kept for callers: page actions belong in the operations row, never in a title row. */
  readonly actions?: ReactNode;
}) {
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  useLayoutEffect(() => {
    // Only a slot that is on screen takes the summary (the phone's top bar hides it); re-check when the window resizes.
    const find = () => {
      const element = document.getElementById(PAGE_SUMMARY_SLOT);
      const shown = element && (element.getClientRects().length > 0 || element.parentElement?.getClientRects().length) ? element : null;
      setSlot((current) => current === shown ? current : shown);
    };
    find();
    window.addEventListener("resize", find);
    return () => window.removeEventListener("resize", find);
  }, []);
  return (
    <header className="oc-identity-band" data-page-heading data-summary-in-shell={slot ? true : undefined}>
      <h1 className="oc-visually-hidden" tabIndex={-1} data-restoration-key="surface-title">{title}</h1>
      {meta ? slot ? createPortal(<span className="oc-page-summary" data-page-summary>{meta}</span>, slot) : <div className="oc-identity-band__meta">{meta}</div> : null}
      {actions ? <div className="oc-identity-band__actions">{actions}</div> : null}
    </header>
  );
}

export interface EvidenceItem { readonly label: string; readonly value: ReactNode; }

const cjk = /[\u3400-\u9fff]/;
function freshnessLabel(instant: string): string {
  const at = new Date(instant);
  if (Number.isNaN(at.getTime())) return instant;
  const sameYear = at.getFullYear() === new Date().getFullYear();
  return new Intl.DateTimeFormat("zh-CN", {
    ...(sameYear ? {} : { year: "numeric" }), month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false,
  }).format(at);
}

/**
 * The quiet line under a page: the facts a person reads (plain-language labels) and when the
 * page was last read. Provenance written for engineers stays one click away under "数据来源".
 */
export function EvidenceFooter({ items, observedAt }: { readonly items: readonly EvidenceItem[]; readonly observedAt?: string }) {
  const facts = items.filter((item) => cjk.test(item.label));
  const provenance = items.filter((item) => !cjk.test(item.label));
  return (
    <footer className="oc-evidence-footer" aria-label="依据与新鲜度">
      {facts.length ? <dl>{facts.map((item) => <div key={item.label}><dt>{item.label}</dt><dd>{item.value}</dd></div>)}</dl> : null}
      {provenance.length ? <details className="oc-evidence-footer__provenance">
        <summary>数据来源</summary>
        <dl>{provenance.map((item) => <div key={item.label}><dt>{item.label}</dt><dd>{item.value}</dd></div>)}</dl>
      </details> : null}
      {observedAt ? <time dateTime={observedAt} title={observedAt}>更新于 {freshnessLabel(observedAt)}</time> : null}
    </footer>
  );
}

export interface AccessibleIndexItem { readonly id: string; readonly label: string; readonly description?: string; readonly group?: string; }
export function AccessibleIndex({
  items, selectedId, onSelect, label = "可访问索引",
}: {
  readonly items: readonly AccessibleIndexItem[];
  readonly selectedId?: string;
  readonly onSelect?: (id: string) => void;
  readonly label?: string;
}) {
  if (!items.length) return <p className="oc-pattern-empty">当前范围没有条目。调整筛选或切换范围。</p>;
  const row = (item: AccessibleIndexItem) => <button type="button" aria-current={item.id === selectedId ? "true" : undefined}
    id={item.id} onClick={() => onSelect?.(item.id)}>
    <span>{item.label}</span>{item.description ? <small>{item.description}</small> : null}{item.group ? <em>{item.group}</em> : null}
  </button>;
  return (
    <nav className="oc-accessible-index" aria-label={label}>
      {items.length > 100 ? <VirtualList items={items} itemKey={(item) => item.id} label={label} estimateSize={72}
        restorationKey={`index:${label}`}>{row}</VirtualList> : <ul>{items.map((item) => <li key={item.id}>{row(item)}</li>)}</ul>}
    </nav>
  );
}

export function UnsupportedSurfaceHandoff({ title, reason }: { readonly title: string; readonly reason: string }) {
  return (
    <section className="oc-unsupported-handoff" aria-labelledby="unsupported-title">
      <p>暂不可用</p>
      <h1 id="unsupported-title" tabIndex={-1} data-restoration-key="surface-title">{title}</h1>
      <span>{reason}</span>
    </section>
  );
}

export interface MobileDestination { readonly id: string; readonly label: string; readonly href: string; readonly current?: boolean; }
export function MobileAppFrame({
  title, backHref, destinations, children,
}: {
  readonly title: string;
  readonly backHref?: string;
  readonly destinations: readonly MobileDestination[];
  readonly children: ReactNode;
}) {
  return (
    <div className="oc-mobile-frame">
      <header>{backHref ? <a href={backHref} aria-label="返回上一层">‹</a> : <span />}<strong>{title}</strong><button type="button" aria-label="打开更多操作">•••</button></header>
      <main>{children}</main>
      <nav aria-label="主要导航">{destinations.map((item) => <a key={item.id} href={item.href} aria-current={item.current ? "page" : undefined}>{item.label}</a>)}</nav>
    </div>
  );
}
