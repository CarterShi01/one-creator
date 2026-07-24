import clsx from "clsx";

export function Block({
  title,
  hint,
  children,
  dead,
}: {
  title: string;
  hint?: string;
  children: React.ReactNode;
  /** 该块的源失联时给出的原因 —— 有值就说明这块的数据不可信 */
  dead?: string | null;
}) {
  return (
    <section className="rounded-lg border border-neutral-200 dark:border-neutral-800 p-4">
      <header className="mb-3 flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold tracking-wide">{title}</h2>
        {hint && <span className="text-xs text-calm">{hint}</span>}
      </header>
      {dead ? <SourceDead reason={dead} /> : children}
    </section>
  );
}

/**
 * 源失联的显式提示。
 *
 * 这是设计里最要紧的一条:空数据【绝不能】看起来像"一切正常"。
 * ADR 0059 记的 gateway_scrape 死件就是"以为在感知、其实探头死了"。
 */
export function SourceDead({ reason }: { reason: string }) {
  return (
    <div className="rounded border border-alarm/40 bg-alarm/5 p-3 text-xs">
      <div className="font-medium text-alarm">源失联 —— 本块数据不可信</div>
      <div className="mt-1 break-all text-calm">{reason}</div>
    </div>
  );
}

/** 无源对象的空占位(裁决 A):名字先在,数据等底层长出来。 */
export function AwaitingSource({ note }: { note: string }) {
  return (
    <div className="rounded border border-dashed border-neutral-300 dark:border-neutral-700 p-3 text-xs text-calm">
      {note}
    </div>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="text-xs text-calm">{children}</div>;
}

export function Sev({ level }: { level: string }) {
  return (
    <span
      className={clsx(
        "rounded px-1.5 py-0.5 text-[10px] font-medium",
        level === "high" && "bg-alarm/10 text-alarm",
        level === "medium" && "bg-gate/10 text-gate",
        level === "low" && "bg-neutral-500/10 text-calm"
      )}
    >
      {level}
    </span>
  );
}

/**
 * 引用/路由行 —— 守设计 §4.1 的四字段契约。
 * 面板只给"去哪",不代执行(tip 是遥控器,不是数据库)。
 */
export function Refs({
  evidence,
  action,
  guide,
}: {
  evidence: string;
  action: string;
  guide: string;
}) {
  return (
    <dl className="mt-2 space-y-0.5 text-[11px] text-calm">
      <div>
        <dt className="inline font-medium">证据 </dt>
        <dd className="inline break-all">{evidence}</dd>
      </div>
      <div>
        <dt className="inline font-medium">去哪做 </dt>
        <dd className="inline break-all">{action}</dd>
      </div>
      <div>
        <dt className="inline font-medium">到了做什么 </dt>
        <dd className="inline">{guide}</dd>
      </div>
    </dl>
  );
}
