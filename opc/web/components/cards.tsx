import clsx from "clsx";
import type { Card } from "@/lib/snapshot";

const COL_LABEL: Record<string, string> = {
  running: "在飞",
  ready: "就绪",
  blocked: "等审批",
};

export function CardRow({ c }: { c: Card }) {
  return (
    <li className="flex items-baseline gap-2 py-1 text-xs">
      <span className="shrink-0 tabular-nums text-calm">#{c.id}</span>
      <span className="truncate">{c.title}</span>
      <span className="ml-auto shrink-0 text-[10px] text-calm">{c.assignee || "—"}</span>
    </li>
  );
}

export function Column({ name, cards }: { name: string; cards: Card[] }) {
  return (
    <div>
      <div className="mb-1 flex items-baseline justify-between">
        <span
          className={clsx(
            "text-xs font-medium",
            name === "blocked" && "text-gate"
          )}
        >
          {COL_LABEL[name] ?? name}
        </span>
        <span className="text-xs tabular-nums text-calm">{cards.length}</span>
      </div>
      {cards.length === 0 ? (
        <div className="text-[11px] text-calm">(无)</div>
      ) : (
        <ul className="divide-y divide-neutral-100 dark:divide-neutral-900">
          {cards.map((c) => (
            <CardRow key={String(c.id)} c={c} />
          ))}
        </ul>
      )}
    </div>
  );
}

export function NameList({ items, max = 14 }: { items: Array<Record<string, unknown>>; max?: number }) {
  const names = items
    .map((r) => String(r.name ?? r.slug ?? r.title ?? r.path ?? ""))
    .filter(Boolean);
  return (
    <div className="text-[11px] leading-relaxed text-calm">
      {names.slice(0, max).join(" · ")}
      {names.length > max && ` … 共 ${names.length}`}
      {names.length === 0 && "(无)"}
    </div>
  );
}
