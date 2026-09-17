import { useQuery } from "@tanstack/react-query";
import type { MobileNextWorkItem } from "@oc/contract/mobile-next";
import { mobileNextQueries } from "@/query";
import { useMobileContext } from "./mobile-context";
import { prepareCompatibilityReturn } from "./mobile-compat";

export function MobileWorkSurface({ onChat }: { readonly onChat: () => void }) {
  const work = useQuery(mobileNextQueries.work());
  const { setPending, scope } = useMobileContext();
  if (work.isPending) return <section className="oc-mobile-next__state" aria-busy="true"><span>WORK</span><h1>正在确认进行中工作</h1></section>;
  if (work.isError) return <section className="oc-mobile-next__state" role="alert"><span>RUNTIME</span><h1>运行事实暂时不可达</h1><button type="button" onClick={() => void work.refetch()}>重新读取</button></section>;
  const rows = work.data.items;
  const unavailable = Object.entries(work.data.sources).filter(([, source]) => source.availability !== "available").map(([name]) => name);
  const taskRef = (row: MobileNextWorkItem) => `kanban://${row.project}/_work/${row.root_task_id}`;
  return <section className="oc-mobile-next__surface" aria-label="进行中">
    <header className="oc-mobile-next__heading"><span>ROOT WORK / LIVE</span><h1>进行中</h1><p>以任务为单位，告诉你它正在哪台机器、由哪个 Agent 推进。</p></header>
    {unavailable.length ? <p className="oc-mobile-next__warning" role="status">{unavailable.join("、")}数据不完整；未知不等于没有运行。</p> : null}
    {!rows.length ? <div className="oc-mobile-next__empty"><strong>{work.data.partial ? "进行中工作暂时无法完整确认" : "当前没有正在进行的工作"}</strong><p>运行、阻塞和等待你回应的任务会在这里出现。</p></div> : <div className="oc-mobile-next__work-list">{rows.map((row: MobileNextWorkItem) => <article key={`${row.project}:${row.root_task_id}`} data-waiting={row.status === "waiting_human" || undefined}>
      <header><span>{row.status === "waiting_human" ? "等待你" : row.status}</span><small>{row.project}</small></header><h2>{row.title}</h2>
      <dl><div><dt>机器</dt><dd>{row.machine ?? "机器未知"}</dd></div><div><dt>Agent</dt><dd>{row.agent ?? "Agent 未知"}</dd></div></dl>
      <footer><button type="button" onClick={() => { setPending({ ref: taskRef(row), kind: "task", label: row.title, legacyHref: `/?v=map&kind=tasks&project=${encodeURIComponent(row.project)}&task=${encodeURIComponent(row.root_task_id)}` }); onChat(); }}>继续对话</button><a href={`/?v=map&kind=tasks&project=${encodeURIComponent(row.project)}&task=${encodeURIComponent(row.root_task_id)}`} onClick={(event) => { const target = event.currentTarget.href.replace(window.location.origin, ""); const context = { ref: taskRef(row), kind: "task" as const, label: row.title, legacyHref: target }; setPending(context); const href = prepareCompatibilityReturn(scope, context, target, "/m/work"); if (!href) event.preventDefault(); }}>查看完整页面</a></footer>
    </article>)}</div>}
  </section>;
}
