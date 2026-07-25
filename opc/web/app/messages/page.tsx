import { Refs, Sev } from "@/components/primitives";
import { NoSnapshot, Shell } from "@/components/shell";
import { groupMessages, toMessages } from "@/lib/channels";
import { loadForChannel } from "@/lib/load";

export const dynamic = "force-dynamic";

const HOME_LABEL: Record<string, string> = {
  projects: "项目",
  team: "团队",
  infra: "基础设施",
  messages: "消息",
};

export default async function MessagesPage() {
  const d = await loadForChannel();
  if (!d.ok) return <NoSnapshot error={d.error} />;

  const groups = groupMessages(toMessages(d.snap));

  return (
    <Shell
      active="messages"
      snap={d.snap}
      ageMinutes={d.ageMinutes}
      stale={d.stale}
      deadCount={d.deadCount}
      sourceCount={d.sourceCount}
    >
      <p className="mb-4 text-xs text-calm">
        什么需要我现在看?消息是浮在项目/团队/基础设施之上的注意力投影 —— 每条都指回它的老家。
      </p>

      {groups.length === 0 ? (
        <div className="text-sm text-calm">没有等你的事。</div>
      ) : (
        <div className="space-y-5">
          {groups.map((g) => (
            <section key={g.label}>
              <h2 className="mb-2 text-xs font-semibold tracking-wide text-calm">
                {g.label} · {g.items.length}
              </h2>
              <ul className="space-y-2">
                {g.items.map((m) => (
                  <li
                    key={m.id}
                    className="rounded border border-neutral-200 p-2.5 dark:border-neutral-800"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-sm leading-snug">{m.summary}</span>
                      <div className="flex shrink-0 items-center gap-1.5">
                        <span className="rounded bg-neutral-500/10 px-1.5 py-0.5 text-[10px] text-calm">
                          {HOME_LABEL[m.home]}
                        </span>
                        <Sev level={m.severity} />
                      </div>
                    </div>
                    {m.action_ref && m.guide ? (
                      <Refs evidence={m.evidence_ref} action={m.action_ref} guide={m.guide} />
                    ) : (
                      <div className="mt-1 text-[11px] text-calm">{m.evidence_ref}</div>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </Shell>
  );
}
