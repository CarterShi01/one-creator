import Link from "next/link";
import { CHANNELS, type Channel } from "@/lib/channels";
import { fmtAge, type Snapshot } from "@/lib/snapshot";

/**
 * 座舱外壳:常驻焦点顶条(横跨四频道)+ 频道 tab 导航。
 * ADR-0065:焦点不是 tab,是整个座舱的取景框。
 */
export function Shell({
  active,
  snap,
  ageMinutes,
  stale,
  deadCount,
  sourceCount,
  children,
}: {
  active: Channel;
  snap: Snapshot;
  ageMinutes: number;
  stale: boolean;
  deadCount: number;
  sourceCount: number;
  children: React.ReactNode;
}) {
  return (
    <div className="mx-auto max-w-7xl p-5">
      {/* 顶条:焦点 + 新鲜度(常驻,横跨四频道) */}
      <header className="flex flex-wrap items-baseline justify-between gap-2 border-b border-neutral-200 pb-2 dark:border-neutral-800">
        <div className="flex items-baseline gap-3">
          <span className="text-base font-semibold">OPC Cockpit</span>
          <span className="text-sm text-neutral-600 dark:text-neutral-400">
            {snap.focus.main_thread || "—"}
          </span>
        </div>
        <div className="text-xs text-calm">
          {fmtAge(ageMinutes)} · {snap.generator}
          {stale && (
            <span className="ml-2 rounded bg-alarm/10 px-1.5 py-0.5 font-medium text-alarm">
              快照陈旧 · dumper 可能已死
            </span>
          )}
          {deadCount > 0 && (
            <span className="ml-2 rounded bg-gate/10 px-1.5 py-0.5 font-medium text-gate">
              {deadCount}/{sourceCount} 源失联
            </span>
          )}
        </div>
      </header>

      {/* 焦点次级:本周 / 不做 */}
      <div className="mt-1 flex flex-wrap gap-x-6 gap-y-1 text-xs text-calm">
        <span>本周:{snap.focus.week_top.join(" · ") || "—"}</span>
        {snap.focus.not_doing.length > 0 && <span>不做:{snap.focus.not_doing.join(" · ")}</span>}
      </div>

      {snap.is_fixture && (
        <div className="mt-2 rounded border border-gate/50 bg-gate/10 px-3 py-1.5 text-xs font-medium text-gate">
          这是【样本数据】,不是真实快照 —— 仅供设计评估
        </div>
      )}

      {/* 四频道 tab */}
      <nav className="mt-3 flex gap-1 border-b border-neutral-200 dark:border-neutral-800">
        {CHANNELS.map((c) => (
          <Link
            key={c.key}
            href={`/${c.key}`}
            title={c.q}
            className={
              "rounded-t px-3 py-1.5 text-sm " +
              (c.key === active
                ? "border-b-2 border-neutral-900 font-semibold dark:border-neutral-100"
                : "text-calm hover:text-neutral-700 dark:hover:text-neutral-300")
            }
          >
            {c.label}
          </Link>
        ))}
      </nav>

      <main className="mt-4">{children}</main>

      <footer className="mt-6 pt-2 text-[11px] text-calm">
        快照 schema v{snap.schema_version} · 已应用意图 {snap.applied_intents.length} 条 ·
        四频道皆投影,真相只在项目的 git 里,面板只路由不代执行
      </footer>
    </div>
  );
}

export function NoSnapshot({ error }: { error: string }) {
  return (
    <main className="mx-auto max-w-7xl p-6">
      <h1 className="text-lg font-semibold">OPC Cockpit</h1>
      <div className="mt-4 rounded border border-alarm/40 bg-alarm/5 p-4 text-sm">
        <div className="font-medium text-alarm">读不到快照</div>
        <div className="mt-1 text-calm">{error}</div>
        <div className="mt-2 text-xs text-calm">
          本地:在 one-creator 跑{" "}
          <code>python3 dumper/dump.py --bus ../oc-cockpit-bus</code>,或用样本快照。
        </div>
      </div>
    </main>
  );
}
