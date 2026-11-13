import { useQuery } from "@tanstack/react-query";
import type { MobileNextWorkItem } from "@oc/contract/mobile-next";
import { mobileNextQueries, taskProjectLabel } from "@/query";
import { mobileTaskHref, navigateMobileHref, useMobileLocation } from "./mobile-router";
import { MobileTaskDetail } from "./MobileTaskDetail";
import { relativeTime } from "./mobile-time";

/** The most urgent held Task inside the affair in Work, where its question and progress live. */
function workTaskHref(row: MobileNextWorkItem): string {
  return mobileTaskHref(row.active_task_ids[0] ?? row.root_task_id);
}

function WorkCard({ row }: { readonly row: MobileNextWorkItem }) {
  const waiting = row.status === "waiting_human";
  const updated = relativeTime(row.updated_at);
  return <article data-waiting={waiting || undefined}>
    <header><span>{waiting ? "等你回答" : "进行中"}</span><small>{taskProjectLabel(row.project)}</small></header>
    <h2>{row.title}</h2>
    <dl>
      <div><dt>Agent</dt><dd>{row.agent ?? "未知"}</dd></div>
      <div><dt>最近进展{updated ? ` · ${updated}` : ""}</dt><dd>{row.progress ?? "还没有进展汇报"}</dd></div>
    </dl>
    <footer><a className={waiting ? "oc-mobile-next__primary" : "oc-mobile-next__secondary"} href={workTaskHref(row)} onClick={(event) => {
      if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault(); navigateMobileHref(workTaskHref(row));
    }}>{waiting ? "去回答问题" : "查看任务"}</a></footer>
  </article>;
}

export function MobileWorkSurface() {
  const location = useMobileLocation();
  const task = new URL(location, window.location.origin).searchParams.get("task");
  const work = useQuery({ ...mobileNextQueries.work(), enabled: !task });
  const rows = work.data?.items ?? [];
  const waiting = rows.filter((row) => row.status === "waiting_human");
  const active = rows.filter((row) => row.status !== "waiting_human");
  const unavailable = Object.values(work.data?.sources ?? {}).some((source) => source.availability !== "available");
  const summary = !rows.length ? "Agent 正在做的任务，和它们等你回答的问题。"
    : [waiting.length ? `${waiting.length} 个等你回答` : "", active.length ? `${active.length} 个进行中` : ""].filter(Boolean).join(" · ");
  if (task && !/^\d+$/.test(task)) return <section className="oc-mobile-next__state" role="alert"><h1>任务链接无效</h1><button onClick={() => navigateMobileHref("/m/work")}>返回工作</button></section>;
  if (task) return <MobileTaskDetail key={task} id={task} />;
  return <section className="oc-mobile-next__surface" aria-label="工作">
    <header className="oc-mobile-next__heading"><h1>工作</h1><p>{summary}</p></header>
    {work.isPending ? <div className="oc-mobile-next__empty" aria-busy="true"><strong>正在读取进行中的任务…</strong></div> : null}
    {(work.isError && work.data === undefined) ? <div className="oc-mobile-next__warning" role="alert"><span>进行中的任务暂时读取不到。</span><button type="button" onClick={() => void work.refetch()}>重新读取</button></div> : null}
    {unavailable ? <p className="oc-mobile-next__warning" role="status">部分数据暂时读取不到，列表可能不完整。</p> : null}
    {!work.isPending && !(work.isError && work.data === undefined) && !rows.length ? <div className="oc-mobile-next__empty">
      <svg aria-hidden="true" viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="16" rx="3" /><path d="M8.5 9.5h7M8.5 14.5h4.5" /></svg>
      <strong>{work.data?.partial ? "暂时无法确认进行中的任务" : "现在没有 Agent 在做的任务"}</strong>
      <p>Agent 领取任务后，它的进展和等你回答的问题会出现在这里。</p>
    </div> : null}
    {waiting.length ? <section className="oc-mobile-next__group" aria-label="等你回答"><h2>等你回答</h2><div className="oc-mobile-next__list">{waiting.map((row) => <WorkCard key={row.root_task_id} row={row} />)}</div></section> : null}
    {active.length ? <section className="oc-mobile-next__group" aria-label="进行中"><h2>进行中</h2><div className="oc-mobile-next__list">{active.map((row) => <WorkCard key={row.root_task_id} row={row} />)}</div></section> : null}
  </section>;
}
