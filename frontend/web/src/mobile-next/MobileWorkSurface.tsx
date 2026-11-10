import { useQuery } from "@tanstack/react-query";
import type { MobileNextWorkItem } from "@oc/contract/mobile-next";
import { mobileNextQueries, taskDetailHref } from "@/query";
import { useMobileContext } from "./mobile-context";
import { prepareCompatibilityReturn } from "./mobile-compat";

/** The most urgent held Task inside the affair, where its question and progress live. */
function projectWorkHref(row: MobileNextWorkItem): string {
  return taskDetailHref(row.project, row.active_task_ids[0] ?? row.root_task_id);
}

export function MobileWorkSurface({ onChat }: { readonly onChat: () => void }) {
  const work = useQuery(mobileNextQueries.work());
  const { setPending, scope } = useMobileContext();
  const rows = work.data?.items ?? [];
  const unavailable = Object.entries(work.data?.sources ?? {}).filter(([, source]) => source.availability !== "available").map(([name]) => name);
  const taskRef = (row: MobileNextWorkItem) => `kanban://${row.project}/_work/${row.root_task_id}`;
  return <section className="oc-mobile-next__surface" aria-label="进行中">
    <header className="oc-mobile-next__heading"><span>ROOT WORK / LIVE</span><h1>进行中</h1><p>以任务为单位，告诉你它由哪个 Agent 推进、最近一次进展是什么。</p></header>
    {work.isPending ? <div className="oc-mobile-next__empty" aria-busy="true"><strong>正在确认进行中任务</strong></div> : null}
    {work.isError ? <div className="oc-mobile-next__warning" role="alert">进行中的任务暂时不可达。<button type="button" onClick={() => void work.refetch()}>重新读取</button></div> : null}
    {unavailable.length ? <p className="oc-mobile-next__warning" role="status">部分数据不完整；未知不等于没有在进行。</p> : null}
    {!work.isPending && !work.isError && !rows.length ? <div className="oc-mobile-next__empty"><strong>{work.data?.partial ? "进行中工作暂时无法完整确认" : "当前没有被 Agent 领取的任务"}</strong><p>Agent 领取的 Task 和等你回答的问题会在这里出现。</p></div> : <div className="oc-mobile-next__work-list">{rows.map((row: MobileNextWorkItem) => <article key={`${row.project}:${row.root_task_id}`} data-waiting={row.status === "waiting_human" || undefined}>
      <header><span>{row.status === "waiting_human" ? "等你回答" : "进行中"}</span><small>{row.project}</small></header><h2>{row.title}</h2>
      <dl><div><dt>Agent</dt><dd>{row.agent ?? "Agent 未知"}</dd></div><div><dt>最近进展</dt><dd>{row.progress ?? "还没有进展汇报"}</dd></div></dl>
      <footer><button type="button" onClick={() => { setPending({ ref: taskRef(row), kind: "task", label: row.title, legacyHref: projectWorkHref(row) }); onChat(); }}>继续对话</button><a href={projectWorkHref(row)} onClick={(event) => { const target = event.currentTarget.href.replace(window.location.origin, ""); const context = { ref: taskRef(row), kind: "task" as const, label: row.title, legacyHref: target }; setPending(context); const href = prepareCompatibilityReturn(scope, context, target, "/m/work"); if (!href) event.preventDefault(); }}>{row.status === "waiting_human" ? "去回答问题" : "查看完整页面"}</a></footer>
    </article>)}</div>}
  </section>;
}
