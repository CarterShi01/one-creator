import { useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { mergeFrozen } from "@/query";
import { scrollerOf, useCollectionMemory } from "./collection-memory";

/**
 * A first screen of cards (resource-experience spec 5–6): a regular grid in
 * ranked order, shown in batches with an explicit 加载更多, never pages and
 * never an endless scroll.
 *
 * The order freezes once the page's reads have settled: refreshed data then
 * updates what a card says but not where it stands, and 「排序有更新」 lets
 * the person re-rank when they choose. Leaving for a detail remembers the
 * order, the batches shown, the scroll position and the card opened; coming
 * back restores them before focusing that card.
 */
export function CollectionGrid({ memoryKey, order: ranked, settled, label, renderCard, batch = 24, heading }: {
  /** `<module>:<view parameters>`: one memory per filtered view. */
  readonly memoryKey: string;
  /** Ids in ranked order (`rankProjects`, `rankMembers`, `rankAgents`). */
  readonly order: readonly string[];
  /** The reads the ranking depends on have answered; the order may freeze. */
  readonly settled: boolean;
  /** Accessible name of the grid, e.g. 「全部项目」. */
  readonly label: string;
  readonly renderCard: (id: string) => ReactNode;
  readonly batch?: number;
  /** The line above the grid: title and how it is ordered. */
  readonly heading?: ReactNode;
}) {
  const memory = useCollectionMemory(memoryKey);
  // Read once per mount: a module entered afresh has already forgotten it (ResourcePage).
  const [remembered] = useState(() => memory.read());
  const initial = useRef(remembered);
  const [frozen, setFrozen] = useState<readonly string[] | null>(initial.current?.order ?? null);
  const [shown, setShown] = useState(Math.max(batch, initial.current?.shown ?? batch));
  const [announcement, setAnnouncement] = useState("");
  const root = useRef<HTMLDivElement>(null);
  const more = useRef<HTMLButtonElement>(null);

  // Freeze the first settled ranking of this visit; a remembered one is already frozen.
  useEffect(() => {
    if (frozen || !settled || !ranked.length) return;
    setFrozen(ranked);
    memory.write({ order: [...ranked] });
  }, [frozen, settled, ranked, memory]);

  const merged = useMemo(() => frozen ? mergeFrozen(frozen, ranked) : { order: ranked, changed: false }, [frozen, ranked]);
  const total = merged.order.length;
  const visible = merged.order.slice(0, shown);

  // Back from a detail: batches first, then scroll, then focus (never focus a card that is not there).
  useLayoutEffect(() => {
    const remembered = initial.current;
    if (!remembered || (remembered.focus === undefined && remembered.scrollTop === undefined)) return;
    const scroller = scrollerOf(root.current);
    if (scroller && remembered.scrollTop !== undefined) scroller.scrollTop = remembered.scrollTop;
    if (!remembered.focus) return;
    const card = root.current?.querySelector<HTMLElement>(`[data-card-id="${CSS.escape(remembered.focus)}"] button, [data-card-id="${CSS.escape(remembered.focus)}"] a`);
    if (card) {
      card.focus({ preventScroll: true });
      card.scrollIntoView?.({ block: "nearest" });
    } else {
      // The object is gone: stay near where it was and put focus on the collection.
      root.current?.querySelector<HTMLElement>("[data-collection-title]")?.focus({ preventScroll: true });
    }
    memory.write({ focus: "" });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const remember = (id: string) => {
    const scroller = scrollerOf(root.current);
    memory.write({ focus: id, shown, scrollTop: scroller?.scrollTop ?? 0, ...(frozen ? { order: [...merged.order] } : {}) });
  };
  const loadMore = () => {
    const next = Math.min(total, shown + batch);
    setShown(next);
    memory.write({ shown: next });
    setAnnouncement(`已加载 ${next - shown} 项，共显示 ${next} 项`);
    // Focus stays on the button so the next batch is one more press away.
    window.requestAnimationFrame(() => more.current?.focus({ preventScroll: true }));
  };
  const rerank = () => {
    setFrozen(ranked);
    memory.write({ order: [...ranked] });
  };

  return <div ref={root} className="oc-collection" data-collection={memoryKey}>
    <header className="oc-collection__head">
      <h2 tabIndex={-1} data-collection-title="">{heading ?? label}</h2>
      {merged.changed ? <button type="button" className="oc-collection__rerank" onClick={rerank}>
        <span>排序有更新</span><strong>刷新查看</strong></button> : null}
    </header>
    <ul className="oc-collection__grid" aria-label={label}
      onClickCapture={(event) => {
        const id = (event.target as HTMLElement).closest<HTMLElement>("[data-card-id]")?.dataset.cardId;
        if (id) remember(id);
      }}>
      {visible.map((id) => <li key={id} data-card-id={id}>{renderCard(id)}</li>)}
    </ul>
    <footer className="oc-collection__more">
      {total > shown
        ? <><span>已显示 {visible.length} / {total}</span><button ref={more} type="button" onClick={loadMore}>加载更多</button></>
        : total > batch ? <span>已显示全部 {total} 项</span> : null}
      <span className="oc-visually-hidden" role="status">{announcement}</span>
    </footer>
  </div>;
}
