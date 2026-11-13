import { defaultRangeExtractor, useVirtualizer } from "@tanstack/react-virtual";
import { useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from "react";

export function VirtualList<T>({ items, itemKey, children, label, estimateSize = 64, role = "list", className = "", focusIndex, onKeyDown, restorationKey }: {
  readonly items: readonly T[]; readonly itemKey: (item: T) => string;
  readonly children: (item: T, index: number) => ReactNode; readonly label: string;
  readonly estimateSize?: number; readonly role?: "list" | "tree"; readonly className?: string;
  readonly focusIndex?: number | undefined; readonly onKeyDown?: (event: KeyboardEvent<HTMLDivElement>) => void;
  readonly restorationKey?: string;
}) {
  const root = useRef<HTMLDivElement>(null);
  const [focused, setFocused] = useState(-1);
  const enabled = items.length > 100;
  const keys = useMemo(() => items.map(itemKey), [items, itemKey]);
  const virtual = useVirtualizer({
    count: items.length, enabled, getScrollElement: () => root.current, estimateSize: () => estimateSize,
    getItemKey: (index) => keys[index]!, overscan: 6,
    rangeExtractor: (range) => [...new Set([...defaultRangeExtractor(range),
      ...(focused >= 0 && focused < items.length ? [focused] : []),
      ...(focusIndex !== undefined && focusIndex >= 0 && focusIndex < items.length ? [focusIndex] : [])])].sort((a, b) => a - b),
  });
  useLayoutEffect(() => {
    if (focusIndex === undefined || focusIndex < 0 || focusIndex >= items.length) return;
    if (enabled) virtual.scrollToIndex(focusIndex, { align: "auto" });
    const frame = requestAnimationFrame(() => root.current?.querySelector<HTMLElement>(`[data-virtual-index="${focusIndex}"] button`)?.focus());
    return () => cancelAnimationFrame(frame);
  }, [focusIndex, enabled, items.length, virtual]);
  const indexes = enabled ? virtual.getVirtualItems().map((item) => item.index) : items.map((_, index) => index);
  return <div ref={root} role={role} aria-label={label} className={`${enabled ? "oc-virtual-list" : ""} ${className}`}
    data-virtualized={enabled || undefined} data-scroll-restoration-key={restorationKey} onFocusCapture={(event) => {
      const wrapper = event.target.closest<HTMLElement>("[data-virtual-index]");
      if (wrapper) setFocused(Number(wrapper.dataset.virtualIndex));
    }} onBlurCapture={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setFocused(-1); }}
    onKeyDown={(event) => {
      onKeyDown?.(event);
      if (event.defaultPrevented) return;
      if (!enabled || !["Home", "End", "ArrowDown", "ArrowUp"].includes(event.key)) return;
      if (event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement) return;
      const next = event.key === "Home" ? 0 : event.key === "End" ? items.length - 1
        : Math.max(0, Math.min(items.length - 1, focused + (event.key === "ArrowDown" ? 1 : -1)));
      event.preventDefault();
      virtual.scrollToIndex(next, { align: "auto" }); setFocused(next);
      requestAnimationFrame(() => root.current?.querySelector<HTMLElement>(`[data-virtual-index="${next}"] button`)?.focus());
    }}>
    <div className={enabled ? "oc-virtual-list__space" : undefined} role="presentation"
      style={enabled ? { height: virtual.getTotalSize() } : undefined}>
      {indexes.map((index) => {
        const item = items[index]!, position = enabled ? virtual.getVirtualItems().find((entry) => entry.index === index) : undefined;
        const style: CSSProperties | undefined = position ? { transform: `translateY(${position.start}px)` } : undefined;
        return <div key={keys[index]} data-index={index} data-virtual-index={index}
          ref={enabled ? virtual.measureElement : undefined} className={enabled ? "oc-virtual-list__item" : undefined}
          style={style} role={role === "tree" ? "presentation" : "listitem"}
          aria-posinset={role === "list" ? index + 1 : undefined} aria-setsize={role === "list" ? items.length : undefined}>
          {children(item, index)}
        </div>;
      })}
    </div>
  </div>;
}
