import { Column, NameList } from "@/components/cards";
import { AwaitingSource, Block, Empty, Refs, Sev } from "@/components/primitives";
import { deadSources, fmtAge, loadSnapshot } from "@/lib/snapshot";

export const dynamic = "force-dynamic"; // 每次请求重读快照,别把陈旧数据缓存住

export default async function Page() {
  const res = await loadSnapshot();

  if (!res.ok) {
    return (
      <main className="mx-auto max-w-7xl p-6">
        <h1 className="text-lg font-semibold">OPC Cockpit</h1>
        <div className="mt-4 rounded border border-alarm/40 bg-alarm/5 p-4 text-sm">
          <div className="font-medium text-alarm">读不到快照</div>
          <div className="mt-1 text-calm">{res.error}</div>
          <div className="mt-2 text-xs text-calm">
            本地开发:<code>npm run dev:fixture</code>(满数据样本),或在 one-creator 跑{" "}
            <code>python3 dumper/dump.py --bus ../oc-cockpit-bus</code>
          </div>
        </div>
      </main>
    );
  }

  const { snap, ageMinutes, stale } = res;
  const dead = deadSources(snap);
  const src = (k: string) => (snap.sources[k]?.ok ? null : snap.sources[k]?.error || "源不可用");
  const wp = snap.work_pipeline;

  return (
    <main className="mx-auto max-w-7xl space-y-3 p-5">
      {/* ── 顶条:焦点 + 新鲜度。"什么时候的 · 谁刷的"必须常驻 ── */}
      <header className="flex flex-wrap items-baseline justify-between gap-2 border-b border-neutral-200 pb-2 dark:border-neutral-800">
        <div className="flex items-baseline gap-3">
          <h1 className="text-base font-semibold">OPC Cockpit</h1>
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
          {dead.length > 0 && (
            <span className="ml-2 rounded bg-gate/10 px-1.5 py-0.5 font-medium text-gate">
              {dead.length}/{Object.keys(snap.sources).length} 源失联
            </span>
          )}
        </div>
      </header>

      {snap.is_fixture && (
        <div className="rounded border border-gate/50 bg-gate/10 px-3 py-1.5 text-xs font-medium text-gate">
          这是【样本数据】,不是真实快照 —— 仅供第一屏设计评估
        </div>
      )}

      {/* 本周重点 / 不做清单 —— 常驻锚,一行放下 */}
      <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs">
        <span className="text-calm">
          本周:{snap.focus.week_top.join(" · ") || "—"}
        </span>
        {snap.focus.not_doing.length > 0 && (
          <span className="text-calm">不做:{snap.focus.not_doing.join(" · ")}</span>
        )}
      </div>

      {/* ── 三栏:左=待裁决(act-first,最高价值) 中=工作流 右=感知堆叠 ── */}
      <div className="grid gap-3 lg:grid-cols-[1.1fr_1fr_0.95fr]">
        {/* 左主栏 */}
        <Block title="待你裁决" hint="blocked + 硬门" dead={src("kanban")}>
          {snap.decision_queue.length === 0 ? (
            <Empty>没有等你的事。</Empty>
          ) : (
            <ul className="space-y-2">
              {snap.decision_queue.map((q) => (
                <li
                  key={q.id}
                  className="rounded border border-neutral-200 p-2.5 dark:border-neutral-800"
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-xs leading-snug">{q.summary}</span>
                    <Sev level={q.severity} />
                  </div>
                  <Refs evidence={q.evidence_ref} action={q.action_ref} guide={q.guide} />
                </li>
              ))}
            </ul>
          )}
        </Block>

        {/* 中栏 */}
        <Block title="工作流" hint={wp.board || "看板"} dead={src("kanban")}>
          <div className="space-y-3">
            <Column name="blocked" cards={wp.blocked} />
            <Column name="running" cards={wp.running} />
            <Column name="ready" cards={wp.ready} />
          </div>
          {wp.recent_events.length > 0 && (
            <div className="mt-3 border-t border-neutral-100 pt-2 text-[11px] text-calm dark:border-neutral-900">
              近期事件 {wp.recent_events.length} 条 · 游标 {wp.cursor}
            </div>
          )}
        </Block>

        {/* 右栏:感知堆叠 */}
        <div className="space-y-3">
          <Block
            title="系统健康"
            hint={`${snap.health.summary.red}/${snap.health.summary.total} 红`}
            dead={src("health")}
          >
            {snap.health.summary.critical_red > 0 ? (
              <ul className="space-y-1 text-[11px]">
                {snap.health.components
                  .filter((c) => c.state === "red" && c.critical)
                  .slice(0, 5)
                  .map((c) => (
                    <li key={c.name}>
                      <span className="font-medium text-alarm">{c.name}</span>
                      <span className="text-calm"> — {c.detail}</span>
                    </li>
                  ))}
              </ul>
            ) : (
              <Empty>关键组件全绿。</Empty>
            )}
          </Block>

          <Block title="成本与带宽" hint="只记计数" dead={src("usage")}>
            <CostView cost={snap.cost} />
          </Block>

          <Block title="机会雷达">
            <AwaitingSource note="底层暂无真相源(裁决 A):名字先在,数据等 idea-factory / opportunity-store 接源。恒为空不是 bug。" />
          </Block>

          <Block title="学习" hint="只有索引" dead={src("memory") && src("notebook")}>
            <NameList items={[...snap.learning.memory, ...snap.learning.notebook]} max={8} />
          </Block>

          <Block title="团队" hint={`${snap.team.roster.length} 个角色`} dead={src("team")}>
            <NameList items={snap.team.roster} max={12} />
          </Block>
        </div>
      </div>

      <footer className="pt-1 text-[11px] text-calm">
        快照 schema v{snap.schema_version} · 已应用意图 {snap.applied_intents.length} 条 ·
        面板只读,每个动作都是路由指引,不代执行
      </footer>
    </main>
  );
}

/** 成本:把数值树摊成几行,别让创始人读 JSON。 */
function CostView({ cost }: { cost: Record<string, unknown> }) {
  const rows: Array<[string, number]> = [];
  const walk = (o: unknown, prefix: string) => {
    if (typeof o === "number") {
      rows.push([prefix, o]);
      return;
    }
    if (o && typeof o === "object") {
      for (const [k, v] of Object.entries(o as Record<string, unknown>)) {
        if (k === "_probes") continue;
        walk(v, prefix ? `${prefix}.${k}` : k);
      }
    }
  };
  walk(cost, "");

  const probes = (cost._probes ?? {}) as Record<string, boolean>;
  const deadProbes = Object.entries(probes).filter(([, v]) => !v).map(([k]) => k);

  return (
    <div className="space-y-1 text-[11px]">
      {rows.length === 0 ? (
        <Empty>暂无计数。</Empty>
      ) : (
        rows.slice(0, 6).map(([k, v]) => (
          <div key={k} className="flex justify-between gap-2">
            <span className="truncate text-calm">{k}</span>
            <span className="tabular-nums">{v.toLocaleString()}</span>
          </div>
        ))
      )}
      {deadProbes.length > 0 && (
        <div className="pt-1 text-gate">探头失联:{deadProbes.join(" · ")}</div>
      )}
    </div>
  );
}
