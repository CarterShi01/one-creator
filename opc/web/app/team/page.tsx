import { NameList } from "@/components/cards";
import { Block } from "@/components/primitives";
import { NoSnapshot, Shell } from "@/components/shell";
import { loadForChannel } from "@/lib/load";

export const dynamic = "force-dynamic";

export default async function TeamPage() {
  const d = await loadForChannel();
  if (!d.ok) return <NoSnapshot error={d.error} />;
  const snap = d.snap;

  return (
    <Shell
      active="team"
      snap={snap}
      ageMinutes={d.ageMinutes}
      stale={d.stale}
      deadCount={d.deadCount}
      sourceCount={d.sourceCount}
    >
      <p className="mb-4 text-xs text-calm">
        我用什么本事?团队是语义/经验型能力 —— 有哪些角色、各自的领域经验与技能。
      </p>

      <div className="grid gap-3 lg:grid-cols-2">
        <Block title="花名册" hint={`${snap.team.roster.length} 个角色`} dead={d.srcErr("team")}>
          <NameList items={snap.team.roster} max={40} />
        </Block>

        <Block
          title="学习沉淀"
          hint="只有索引,没有正文"
          dead={d.srcErr("memory") && d.srcErr("notebook")}
        >
          <div className="space-y-2 text-[11px] text-calm">
            <div>记忆 {snap.learning.memory.length} 条 · 知识 {snap.learning.notebook.length} 条</div>
            <NameList
              items={[...snap.learning.memory, ...snap.learning.notebook]}
              max={16}
            />
          </div>
        </Block>
      </div>

      <p className="mt-4 text-[11px] text-calm">
        团队/记忆可经消息回流意图编辑(ADR-0063);公网写的是提案,私域校验后应用。
      </p>
    </Shell>
  );
}
