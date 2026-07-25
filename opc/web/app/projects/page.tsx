import { Column } from "@/components/cards";
import { AwaitingSource, Block, Empty } from "@/components/primitives";
import { NoSnapshot, Shell } from "@/components/shell";
import { toProjects } from "@/lib/channels";
import { loadForChannel } from "@/lib/load";

export const dynamic = "force-dynamic";

export default async function ProjectsPage() {
  const d = await loadForChannel();
  if (!d.ok) return <NoSnapshot error={d.error} />;

  const proj = toProjects(d.snap);
  const instReds = proj.instanceHealth.filter((c) => c.state === "red");

  return (
    <Shell
      active="projects"
      snap={d.snap}
      ageMinutes={d.ageMinutes}
      stale={d.stale}
      deadCount={d.deadCount}
      sourceCount={d.sourceCount}
    >
      <p className="mb-4 text-xs text-calm">
        我正在用能力干什么?一切皆项目 —— 每个项目一个私有 git 目录,实例/看板/消耗都在这里。
      </p>

      <div className="grid gap-3 lg:grid-cols-[1fr_1fr]">
        {/* 当前看板(第一版:整板作为"当前项目";per-project 切分待 dumper 补) */}
        <Block title="当前看板" hint={proj.board.board || "看板"} dead={d.srcErr("kanban")}>
          <div className="space-y-3">
            <Column name="blocked" cards={proj.board.blocked} />
            <Column name="running" cards={proj.board.running} />
            <Column name="ready" cards={proj.board.ready} />
          </div>
        </Block>

        <div className="space-y-3">
          {/* 裁决 B:实例死活归项目 */}
          <Block title="实例健康" hint="正在跑的东西死没死" dead={d.srcErr("health")}>
            {instReds.length === 0 ? (
              <Empty>运行态组件全绿。</Empty>
            ) : (
              <ul className="space-y-1 text-[11px]">
                {instReds.slice(0, 8).map((c) => (
                  <li key={c.name}>
                    <span className={c.critical ? "font-medium text-alarm" : "text-gate"}>
                      {c.name}
                    </span>
                    <span className="text-calm"> — {c.detail}</span>
                  </li>
                ))}
              </ul>
            )}
          </Block>

          {/* 频道内业务分组(设计 §4.5):项目类别。数据源未接,诚实标注 */}
          <Block title="项目类别" hint="频道内分组">
            <ul className="space-y-1.5">
              {proj.categories.map((c) => (
                <li key={c.key} className="text-xs">
                  <span className="font-medium">{c.label}</span>
                  <span className="ml-2 text-calm">{c.note}</span>
                </li>
              ))}
            </ul>
            <div className="mt-2">
              <AwaitingSource note="per-project 数据源未接:快照现为整板,未按项目切(PLAN §7 未决 5)。类别先作结构脚手架。" />
            </div>
          </Block>
        </div>
      </div>
    </Shell>
  );
}
