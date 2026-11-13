import { useState } from "react";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import type { ReconciliationRun } from "@oc/contract/agent-knowledge";
import { agentKnowledgeApi } from "@/query/agent-knowledge.api";
import { agentKnowledgeQueries } from "@/query/agent-knowledge.queries";
import { operationsApi } from "@/query/operations.api";
import { probeQueries } from "@/query/probe.queries";
import { spaceApi } from "@/query/space.api";
import { spaceQueries } from "@/query/space.queries";
import { invalidateAfterReceipt } from "@/query";
import { useOperationMutation } from "@/query/operation-mutation";
import { navigateMobileHref, useMobileLocation } from "./mobile-router";

type ReviewKind = "exact" | "promotion" | "team";
const names: Readonly<Record<ReviewKind, string>> = { exact: "精确更新", promotion: "资料保存", team: "团队草案" };
function href(kind: ReviewKind, values: Readonly<Record<string, string>> = {}): string {
  return `/m/review?${new URLSearchParams({ kind, ...values })}`;
}
function Failure({ retry }: { readonly retry: () => void }) {
  return <p className="oc-mobile-next__warning" role="alert">审阅内容暂时无法读取。<button type="button" onClick={retry}>重新读取</button></p>;
}
function ExactReview({ selected }: { readonly selected: string }) {
  const overview = useQuery(agentKnowledgeQueries.overview());
  const detail = useQuery({ ...agentKnowledgeQueries.run(selected), enabled: !!selected });
  const [pending, setPending] = useState<{ run: string; digest: string; decision: "approve_exact" | "dismiss"; key: string } | null>(null);
  const [notice, setNotice] = useState("");
  const mutation = useOperationMutation({
    mutationFn: (input: NonNullable<typeof pending>) => agentKnowledgeApi.decide(input.run, {
      plan_digest: input.digest, decision: input.decision, idempotency_key: input.key,
    }),
    onSuccess: async (run) => {
      setPending(null); setNotice(run.state === "finalized" ? "这一版更新已收到完成回执。" : run.state === "dismissed" ? "这一版计划已驳回。" : "决策已保存，执行结果以最新回执为准。");
      await invalidateAfterReceipt([["agent"], ["space"], ["operations"]]);
    },
  });
  const resume = useOperationMutation({
    mutationFn: (input: { readonly run: string; readonly digest: string }) => agentKnowledgeApi.resume(input.run, input.digest),
    onSuccess: async () => { setNotice("已提交这一版的继续处理请求，结果以最新回执为准。"); await invalidateAfterReceipt([["agent"], ["space"], ["operations"]]); },
  });
  const run = detail.data;
  const choose = (run: ReconciliationRun, decision: "approve_exact" | "dismiss") => {
    if (run.plan_digest) setPending({ run: run.run_ref, digest: run.plan_digest, decision, key: crypto.randomUUID() });
  };
  if (!selected) return <>
    <p>只审阅已生成的计划，不读取或接管 Agent 原生会话。</p>
    {overview.isPending ? <p role="status">正在读取更新计划…</p> : overview.isError && !overview.data ? <Failure retry={() => void overview.refetch()} />
      : <div className="oc-mobile-next__list">{overview.data?.runs.map((run) => <article key={run.run_ref}>
        <h2>{run.state === "awaiting_review" ? "等待审阅的精确更新" : run.state === "finalized" ? "已完成的更新" : "更新计划"}</h2>
        <p>{new Date(run.updated_at).toLocaleString("zh-CN")}</p>
        <button type="button" onClick={() => navigateMobileHref(href("exact", { run: run.run_ref }))}>查看计划</button>
      </article>)}</div>}
    {overview.data?.runs.length === 0 ? <p>没有可审阅的更新计划。</p> : null}
  </>;
  return <>
    <button type="button" onClick={() => navigateMobileHref(href("exact"))}>← 返回更新计划</button>
    {detail.isPending ? <p role="status">正在读取精确计划…</p> : detail.isError && !run ? <Failure retry={() => void detail.refetch()} /> : run ? <>
      <h2>这一版准备改什么</h2>
      {run.plan_digest ? <details><summary>核对当前版本</summary><code>{run.plan_digest}</code></details> : null}
      {run.plan?.operations.map((operation) => <article className="oc-mobile-next__review" key={operation.operation_id}>
        <h3>{operation.action === "write_project_context" ? "保存项目资料" : operation.action === "create_team_draft" ? "建立团队草案"
          : operation.action === "create_schedule" ? "建立已审阅的安排" : "保留证据，不做写入"}</h3>
        <p>{operation.reason}</p><p><code>{operation.target_ref}</code></p>
        <details><summary>查看改动内容与来源</summary><pre>{JSON.stringify(operation.payload, null, 2)}</pre><ul>{operation.evidence_refs.map((ref) => <li key={ref}><code>{ref}</code></li>)}</ul></details>
      </article>)}
      {!run.plan ? <p role="status">当前计划尚未提供可确认的改动，不能批准。</p> : null}
      <div className="oc-mobile-next__actions">
        {run.plan && run.plan_digest && run.allowed_decisions.includes("approve_exact") ? <button className="oc-mobile-next__primary" disabled={mutation.isPending} onClick={() => choose(run, "approve_exact")}>批准这一版计划</button> : null}
        {run.plan_digest && run.allowed_decisions.includes("dismiss") ? <button disabled={mutation.isPending} onClick={() => choose(run, "dismiss")}>驳回这一版</button> : null}
        {run.plan_digest && run.state === "failed_retriable" ? <button disabled={resume.isPending} onClick={() => resume.mutate({ run: run.run_ref, digest: run.plan_digest! })}>重试这一版更新</button> : null}
      </div>
      {run.receipts.length ? <details><summary>处理回执 · {run.receipts.length}</summary><pre>{JSON.stringify(run.receipts, null, 2)}</pre></details> : null}
    </> : null}
    {pending ? <section className="oc-mobile-next__review" aria-label="确认精确更新">
      <h3>{pending.decision === "approve_exact" ? "确认批准预览的这一版？" : "确认驳回这一版？"}</h3>
      <p>仅针对刚才查看的版本；计划有变化时服务器会拒绝，不会替你批准新内容。</p>
      <details><summary>核对版本</summary><code>{pending.digest}</code></details>
      <button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate(pending)}>确认</button><button type="button" disabled={mutation.isPending} onClick={() => setPending(null)}>取消</button>
    </section> : null}
    {notice ? <p role="status">{notice}</p> : null}
    {mutation.isError ? <p role="alert">{mutation.error instanceof Error ? mutation.error.message : "决策没有保存，请重试。"}</p> : null}
    {resume.isError ? <p role="alert">{resume.error instanceof Error ? resume.error.message : "重试请求没有保存。"}</p> : null}
  </>;
}

function PromotionReview({ project, selected }: { readonly project: string; readonly selected: string }) {
  const projects = useInfiniteQuery(spaceQueries.index("", ""));
  const list = useInfiniteQuery({ ...spaceQueries.knowledgePromotions(project, "pending"), enabled: !!project && !selected });
  const detail = useQuery({ ...spaceQueries.knowledgePromotion(project, selected), enabled: !!project && !!selected });
  const [pending, setPending] = useState<{ id: string; revision: number; decision: "approve" | "reject" } | null>(null);
  const [notice, setNotice] = useState("");
  const mutation = useOperationMutation({
    mutationFn: (input: NonNullable<typeof pending>) => spaceApi.decideKnowledgePromotion(project, input.id, input.decision, input.revision),
    onSuccess: async (value) => {
      setPending(null); setNotice(value.promotion.state === "applied" ? "资料已收到保存回执。" : value.promotion.state === "rejected" ? "这份资料已拒绝。" : "审阅已记录；是否已应用以保存回执为准。");
      await invalidateAfterReceipt([["space"], ["message"]]);
    },
  });
  return <>
    <label>项目<select value={project} onChange={(event) => navigateMobileHref(href("promotion", event.target.value ? { project: event.target.value } : {}))}>
      <option value="">选择项目</option>{projects.data?.pages.flatMap((page) => page.projects).map((value) => <option key={value.slug} value={value.slug}>{value.title}</option>)}
    </select></label>
    {projects.hasNextPage ? <button disabled={projects.isFetchingNextPage} onClick={() => void projects.fetchNextPage()}>更多项目</button> : null}
    {projects.isError ? <Failure retry={() => void projects.refetch()} /> : null}
    {project && !selected ? list.isPending ? <p role="status">正在读取待保存资料…</p> : list.isError && !list.data ? <Failure retry={() => void list.refetch()} />
      : <><div className="oc-mobile-next__list">{list.data?.pages.flatMap((page) => page.promotions).map((promotion) => <article key={promotion.promotion_id}>
        <h2>{promotion.title}</h2><p>{promotion.path}</p><button onClick={() => navigateMobileHref(href("promotion", { project, promotion: promotion.promotion_id }))}>预览资料</button>
      </article>)}</div>{list.hasNextPage ? <button disabled={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()}>更多资料</button> : null}
      {list.data?.pages.every((page) => page.promotions.length === 0) ? <p>没有等待审阅的资料。</p> : null}</> : null}
    {project && selected ? detail.isPending ? <p role="status">正在读取资料预览…</p> : detail.isError && !detail.data ? <Failure retry={() => void detail.refetch()} /> : detail.data ? <>
      <button onClick={() => navigateMobileHref(href("promotion", { project }))}>← 返回待保存资料</button>
      <h2>{detail.data.promotion.title}</h2><p>目标：{detail.data.promotion.target_ref}</p>
      <pre>{detail.data.draft?.content ?? detail.data.application_body ?? "没有提供可预览的正文。"}</pre>
      <ul>{detail.data.promotion.source_refs.map((ref) => <li key={ref}><code>{ref}</code></li>)}</ul>
      {detail.data.draft?.truncated ? <p role="status">正文已按读取上限截断，请确认完整证据后再批准。</p> : null}
      {detail.data.promotion.state === "pending" ? <div className="oc-mobile-next__actions">
        <button disabled={mutation.isPending || !detail.data.draft && !detail.data.application_body} onClick={() => setPending({ id: selected, revision: detail.data!.promotion.revision, decision: "approve" })}>批准保存</button>
        <button disabled={mutation.isPending} onClick={() => setPending({ id: selected, revision: detail.data!.promotion.revision, decision: "reject" })}>拒绝保存</button>
      </div> : <p role="status">这份资料已经处理，当前状态：{detail.data.promotion.state === "applied" ? "已保存" : detail.data.promotion.state === "rejected" ? "已拒绝" : "已批准，等待保存"}。</p>}
      {detail.data.promotion.receipt ? <details><summary>保存回执</summary><pre>{JSON.stringify(detail.data.promotion.receipt, null, 2)}</pre></details> : null}
    </> : null : null}
    {pending ? <section className="oc-mobile-next__review" aria-label="确认资料审阅"><h3>{pending.decision === "approve" ? "确认批准当前预览版本？" : "确认拒绝当前版本？"}</h3>
      <p>服务器会核对预览时的版本，不接受过期决定。</p><button disabled={mutation.isPending} onClick={() => mutation.mutate(pending)}>确认</button><button disabled={mutation.isPending} onClick={() => setPending(null)}>取消</button>
    </section> : null}
    {notice ? <p role="status">{notice}</p> : null}{mutation.isError ? <p role="alert">{mutation.error instanceof Error ? mutation.error.message : "资料审阅没有保存。"}</p> : null}
  </>;
}

function TeamReview() {
  const principal = useQuery(probeQueries.principal());
  const permitted = principal.data?.principal?.permissions?.includes("team.govern") ?? false;
  const drafts = useQuery({ queryKey: ["operations", "drafts"], queryFn: ({ signal }) => operationsApi.drafts(signal), enabled: permitted });
  const [pending, setPending] = useState<{ id: string; title: string; decision: "approve" | "dismiss" } | null>(null);
  const [note, setNote] = useState(""), [notice, setNotice] = useState("");
  const mutation = useOperationMutation({
    mutationFn: (input: NonNullable<typeof pending>) => operationsApi.decideDraft(input.id, input.decision, note.trim()),
    onSuccess: async () => { setPending(null); setNote(""); setNotice("审核已记录。批准只授权后续实施，不表示改动已经生效。"); await invalidateAfterReceipt([["operations"], ["space"], ["message"]]); },
  });
  if (!permitted) return <p role="status">当前账号没有团队草案审核权限。</p>;
  return <>
    {drafts.isPending ? <p role="status">正在读取团队草案…</p> : drafts.isError && !drafts.data ? <Failure retry={() => void drafts.refetch()} />
      : <div className="oc-mobile-next__list">{drafts.data?.drafts.map((draft) => <article key={draft.draft_id}>
        <h2>{draft.title}</h2><p>{draft.reason}</p>{draft.effect ? <p>{draft.effect}</p> : null}
        {draft.legacy ? <details><summary>查看改动预览</summary><pre>{JSON.stringify(draft.legacy, null, 2)}</pre></details> : null}
        <ul>{draft.targets.map((target, index) => <li key={index}><code>{target.object_ref ?? target.path ?? target.layer}</code></li>)}</ul>
        {["pending", "candidate"].includes(draft.status) ? <div className="oc-mobile-next__actions">
          <button disabled={mutation.isPending} onClick={() => setPending({ id: draft.draft_id, title: draft.title, decision: "approve" })}>批准进入实施</button>
          <button disabled={mutation.isPending} onClick={() => setPending({ id: draft.draft_id, title: draft.title, decision: "dismiss" })}>驳回草案</button>
        </div> : <p role="status">当前草案已处理。</p>}
      </article>)}</div>}
    {drafts.data?.drafts.length === 0 ? <p>没有等待审阅的团队草案。</p> : null}
    {pending ? <section className="oc-mobile-next__review" aria-label="确认团队草案审阅"><h3>{pending.title}</h3>
      <p>{pending.decision === "approve" ? "确认批准进入实施？这不会把草案显示成已生效。" : "确认驳回这份草案？"}</p>
      <label>审核说明<textarea rows={3} maxLength={1000} value={note} onChange={(event) => setNote(event.target.value)} /></label>
      <button disabled={mutation.isPending} onClick={() => mutation.mutate(pending)}>确认</button><button disabled={mutation.isPending} onClick={() => setPending(null)}>取消</button>
    </section> : null}
    {notice ? <p role="status">{notice}</p> : null}{mutation.isError ? <p role="alert">{mutation.error instanceof Error ? mutation.error.message : "审核没有保存。"}</p> : null}
  </>;
}

export function MobileReviewsSurface() {
  const location = useMobileLocation(), params = new URL(location, window.location.origin).searchParams;
  const selected = params.get("kind"), kind: ReviewKind = selected === "promotion" || selected === "team" ? selected : "exact";
  if (selected !== null && !["exact", "promotion", "team"].includes(selected)) return <section className="oc-mobile-next__state" role="alert"><h1>审阅链接无效</h1><button onClick={() => navigateMobileHref("/m/review")}>返回审阅</button></section>;
  return <section className="oc-mobile-next__surface" aria-label="审阅">
    <header className="oc-mobile-next__heading"><h1>审阅</h1><p>先看目标、改动与证据，再确认具体版本。</p></header>
    <label>审阅类型<select value={kind} onChange={(event) => {
      const value = event.target.value;
      if (value === "exact" || value === "promotion" || value === "team") navigateMobileHref(href(value));
    }}>{Object.entries(names).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
    {kind === "exact" ? <ExactReview key={params.get("run") ?? ""} selected={params.get("run") ?? ""} />
      : kind === "promotion" ? <PromotionReview key={`${params.get("project")}:${params.get("promotion")}`} project={params.get("project") ?? ""} selected={params.get("promotion") ?? ""} />
        : <TeamReview />}
  </section>;
}
