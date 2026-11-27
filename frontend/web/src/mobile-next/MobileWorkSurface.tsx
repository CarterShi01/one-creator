import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import type { MobileNextWorkItem } from "@oc/contract/mobile-next";
import { mobileNextQueries, queryKeys, taskProjectLabel, workApi } from "@/query";
import { mobileTaskHref, navigateMobileHref, useMobileLocation } from "./mobile-router";
import { MobileTaskDetail } from "./MobileTaskDetail";
import { relativeTime } from "./mobile-time";

function WorkMode({ results = false }: { readonly results?: boolean }) {
  return <div className="oc-mobile-next__actions" aria-label="工作列表范围">
    <button type="button" aria-pressed={!results} onClick={() => navigateMobileHref("/m/work")}>正在推进</button>
    <button type="button" aria-pressed={results} onClick={() => navigateMobileHref("/m/work?view=results")}>已完成结果</button>
  </div>;
}

function MobileResults() {
  const done = useInfiniteQuery({
    queryKey: queryKeys.work.column("done", "", ""), initialPageParam: "",
    queryFn: ({ pageParam, signal }) => workApi.column("done", "", "", pageParam, signal),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    staleTime: 10_000, retry: false,
  });
  const rows = [...new Map(done.data?.pages.flatMap((page) => page.tasks).map((task) => [task.id, task]) ?? []).values()];
  return <section className="oc-mobile-next__surface" aria-label="已完成工作结果">
    <header className="oc-mobile-next__heading"><h1>工作结果</h1><p>按现有看板的已完成根任务分页读取，不包含已归档工作，也不冒充全部历史。</p></header>
    <WorkMode results />
    {done.isPending ? <p role="status">正在读取结果…</p> : null}
    {done.isError ? <p role="alert">{done.error instanceof Error ? done.error.message : "结果读取失败。"} <button onClick={() => void done.refetch()}>重新读取</button></p> : null}
    {!done.isPending && !done.isError && !rows.length ? <p>当前没有可见的已完成工作。</p> : null}
    <div className="oc-mobile-next__list">{rows.map((task) => <article key={task.id}><h2>{task.title}</h2><p>{taskProjectLabel(task.project)}</p>
      <button type="button" onClick={() => navigateMobileHref(mobileTaskHref(task.id))}>查看进展、结果与证据</button></article>)}</div>
    {done.hasNextPage ? <button disabled={done.isFetchingNextPage} onClick={() => void done.fetchNextPage()}>加载更多结果</button> : null}
  </section>;
}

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
  const params = new URL(location, window.location.origin).searchParams;
  const task = params.get("task"), results = params.get("view") === "results";
  const work = useQuery({ ...mobileNextQueries.work(), enabled: !task && !results });
  const rows = work.data?.items ?? [];
  const waiting = rows.filter((row) => row.status === "waiting_human");
  const active = rows.filter((row) => row.status !== "waiting_human");
  const unavailable = Object.values(work.data?.sources ?? {}).some((source) => source.availability !== "available");
  const summary = !rows.length ? "Agent 正在做的任务，和它们等你回答的问题。"
    : [waiting.length ? `${waiting.length} 个等你回答` : "", active.length ? `${active.length} 个进行中` : ""].filter(Boolean).join(" · ");
  if (task && !/^\d+$/.test(task)) return <section className="oc-mobile-next__state" role="alert"><h1>任务链接无效</h1><button onClick={() => navigateMobileHref("/m/work")}>返回工作</button></section>;
  if (task) return <MobileTaskDetail key={task} id={task} />;
  if (results) return <MobileResults />;
  return <section className="oc-mobile-next__surface" aria-label="工作">
    <header className="oc-mobile-next__heading"><h1>工作</h1><p>{summary}</p></header>
    <WorkMode />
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
