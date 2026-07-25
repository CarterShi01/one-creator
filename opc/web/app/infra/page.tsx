import { AwaitingSource, Block, Empty } from "@/components/primitives";
import { NoSnapshot, Shell } from "@/components/shell";
import { toInfra } from "@/lib/channels";
import { loadForChannel } from "@/lib/load";

export const dynamic = "force-dynamic";

/** 成本数值树摊平成几行。 */
function costRows(cost: Record<string, unknown>): Array<[string, number]> {
  const rows: Array<[string, number]> = [];
  const walk = (o: unknown, prefix: string) => {
    if (typeof o === "number") return void rows.push([prefix, o]);
    if (o && typeof o === "object") {
      for (const [k, v] of Object.entries(o as Record<string, unknown>)) {
        if (k === "_probes") continue;
        walk(v, prefix ? `${prefix}.${k}` : k);
      }
    }
  };
  walk(cost, "");
  return rows;
}

export default async function InfraPage() {
  const d = await loadForChannel();
  if (!d.ok) return <NoSnapshot error={d.error} />;

  const infra = toInfra(d.snap);
  const capReds = infra.capacityHealth.filter((c) => c.state === "red");
  const rows = costRows(infra.cost);

  return (
    <Shell
      active="infra"
      snap={d.snap}
      ageMinutes={d.ageMinutes}
      stale={d.stale}
      deadCount={d.deadCount}
      sourceCount={d.sourceCount}
    >
      <p className="mb-4 text-xs text-calm">
        我能调动什么?基础设施是资源/产能能力的存量清单 —— "我有什么牌"。
        实例不在这里(裁决 A),正在跑的东西归项目。
      </p>

      <div className="grid gap-3 lg:grid-cols-2">
        {/* 裁决 B:资源存量(host/substrate 层)归基础设施 */}
        <Block title="资源存量" hint="机器 / 底料在不在手上" dead={d.srcErr("health")}>
          {capReds.length === 0 ? (
            <Empty>资源层组件全绿。</Empty>
          ) : (
            <ul className="space-y-1 text-[11px]">
              {capReds.slice(0, 10).map((c) => (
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

        <Block title="账号用量" hint="只记计数,不记内容" dead={d.srcErr("usage")}>
          {rows.length === 0 ? (
            <Empty>暂无计数。</Empty>
          ) : (
            <div className="space-y-1 text-[11px]">
              {rows.slice(0, 8).map(([k, v]) => (
                <div key={k} className="flex justify-between gap-2">
                  <span className="truncate text-calm">{k}</span>
                  <span className="tabular-nums">{v.toLocaleString()}</span>
                </div>
              ))}
            </div>
          )}
        </Block>

        {/* 能力清单:脑的各项能力(配 cron/管团队…)。数据源未接,诚实标注 */}
        <Block title="能力清单" hint="机器 · 账号 · 脑的各项能力">
          <AwaitingSource note="能力存量(配 cron 的能力 / 管理团队的能力 / 有哪些机器与账号)尚无独立数据源,待 dumper 的 infra 声明接入。这里是四频道里最需要新数据的一块。" />
        </Block>
      </div>
    </Shell>
  );
}
