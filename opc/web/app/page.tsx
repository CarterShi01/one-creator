import {
  AwaitingSource,
  Block,
  Empty,
  Refs,
  Sev,
} from "@/components/primitives";
import { deadSources, fmtAge, loadSnapshot } from "@/lib/snapshot";

export const dynamic = "force-dynamic"; // 每次请求重读快照,别把陈旧数据缓存住

export default async function Page() {
  const res = await loadSnapshot();

  if (!res.ok) {
    return (
      <main className="mx-auto max-w-6xl p-6">
        <h1 className="text-lg font-semibold">OPC Cockpit</h1>
        <div className="mt-4 rounded border border-alarm/40 bg-alarm/5 p-4 text-sm">
          <div className="font-medium text-alarm">读不到快照</div>
          <div className="mt-1 text-calm">{res.error}</div>
          <div className="mt-2 text-xs text-calm">
            本地开发:先在 one-creator 跑 <code>python3 dumper/dump.py --bus ../oc-cockpit-bus</code>
          </div>
        </div>
      </main>
    );
  }

  const { snap, ageMinutes, stale } = res;
  const dead = deadSources(snap);
  const src = (k: string) => (snap.sources[k]?.ok ? null : snap.sources[k]?.error || "源不可用");

  return (
    <main className="mx-auto max-w-6xl space-y-4 p-6">
      {/* 顶条:焦点 + 新鲜度。什么时候的 · 谁刷的 —— 每屏都要能一眼看到 */}
      <header className="flex flex-wrap items-baseline justify-between gap-2 border-b border-neutral-200 pb-3 dark:border-neutral-800">
        <h1 className="text-lg font-semibold">OPC Cockpit</h1>
        <div className="text-xs text-calm">
          {fmtAge(ageMinutes)} · {snap.generator}
          {stale && (
            <span className="ml-2 rounded bg-alarm/10 px-1.5 py-0.5 font-medium text-alarm">
              快照陈旧 —— dumper 可能已死
            </span>
          )}
        </div>
      </header>

      {dead.length > 0 && (
        <div className="rounded border border-gate/40 bg-gate/5 px-3 py-2 text-xs">
          <span className="font-medium text-gate">
            {dead.length}/{Object.keys(snap.sources).length} 个源失联
          </span>
          <span className="ml-2 text-calm">{dead.join(" · ")} —— 相关块的数据不可信</span>
        </div>
      )}

      <Block title="焦点" hint="当前主线 / 本周重点 / 不做清单" dead={src("focus")}>
        <div className="text-sm font-medium">{snap.focus.main_thread || "—"}</div>
        <ul className="mt-2 list-disc pl-5 text-sm">
          {snap.focus.week_top.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
        {snap.focus.not_doing.length > 0 && (
          <div className="mt-2 text-xs text-calm">
            不做:{snap.focus.not_doing.join(" · ")}
          </div>
        )}
      </Block>

      {/* act-first:最高价值的一块排最前(设计 §4.1) */}
      <Block
        title="待你裁决"
        hint="blocked 卡 + 硬门,派生自看板"
        dead={src("kanban")}
      >
        {snap.decision_queue.length === 0 ? (
          <Empty>没有等你的事。</Empty>
        ) : (
          <ul className="space-y-3">
            {snap.decision_queue.map((q) => (
              <li key={q.id} className="rounded border border-neutral-200 p-3 dark:border-neutral-800">
                <div className="flex items-start justify-between gap-2">
                  <span className="text-sm">{q.summary}</span>
                  <Sev level={q.severity} />
                </div>
                <Refs evidence={q.evidence_ref} action={q.action_ref} guide={q.guide} />
              </li>
            ))}
          </ul>
        )}
      </Block>

      <div className="grid gap-4 md:grid-cols-2">
        <Block title="工作流" hint={snap.work_pipeline.board || "看板"} dead={src("kanban")}>
          <div className="grid grid-cols-3 gap-2 text-center text-sm">
            {(["ready", "running", "blocked"] as const).map((k) => (
              <div key={k} className="rounded bg-neutral-100 p-2 dark:bg-neutral-900">
                <div className="text-lg font-semibold">{snap.work_pipeline[k].length}</div>
                <div className="text-[11px] text-calm">{k}</div>
              </div>
            ))}
          </div>
        </Block>

        <Block
          title="系统健康"
          hint={`${snap.health.summary.red}/${snap.health.summary.total} 红`}
          dead={src("health")}
        >
          {snap.health.summary.critical_red > 0 ? (
            <div className="text-sm">
              <span className="font-medium text-alarm">
                {snap.health.summary.critical_red} 个关键组件红
              </span>
              <ul className="mt-2 space-y-1 text-xs text-calm">
                {snap.health.components
                  .filter((c) => c.state === "red" && c.critical)
                  .slice(0, 6)
                  .map((c) => (
                    <li key={c.name}>
                      <span className="font-medium">{c.name}</span> — {c.detail}
                    </li>
                  ))}
              </ul>
            </div>
          ) : (
            <Empty>关键组件全绿。</Empty>
          )}
        </Block>

        <Block title="成本与带宽" hint="只记计数,不记内容" dead={src("usage")}>
          <pre className="overflow-x-auto text-[11px] text-calm">
            {JSON.stringify(snap.cost, null, 2)}
          </pre>
        </Block>

        <Block title="机会雷达">
          <AwaitingSource note="底层暂无真相源(ADR 0062 裁决 A):对象名先在,数据等 idea-factory / opportunity-store 接源。恒为空不是 bug。" />
        </Block>

        <Block title="团队" hint={`${snap.team.roster.length} 个角色`} dead={src("team")}>
          <div className="text-xs text-calm">
            {snap.team.roster
              .slice(0, 12)
              .map((r) => String((r as { name?: string }).name ?? ""))
              .filter(Boolean)
              .join(" · ")}
            {snap.team.roster.length > 12 && " …"}
          </div>
        </Block>

        <Block title="学习" hint="只有索引,没有正文" dead={src("memory") && src("notebook")}>
          <div className="text-xs text-calm">
            记忆 {snap.learning.memory.length} 条 · 知识 {snap.learning.notebook.length} 条
          </div>
        </Block>
      </div>

      <footer className="pt-2 text-[11px] text-calm">
        快照 schema v{snap.schema_version} · 已应用意图 {snap.applied_intents.length} 条 ·
        面板只读,所有动作都是路由指引
      </footer>
    </main>
  );
}
