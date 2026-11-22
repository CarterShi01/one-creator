import { useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  agentKnowledgeApi, agentKnowledgeQueries, hubApi, invalidateAfterReceipt, operationsApi, queryClient,
  REVIEW_KIND_LABELS, spaceApi, spaceQueries, workApi, workQueries,
} from "@/query";
import type { ReviewItem } from "@/query";
import { useOperationMutation } from "@/query/operation-mutation";

type Of<K extends ReviewItem["kind"]> = Extract<ReviewItem, { kind: K }>;

/** Everything a decision can change; the resource stream refreshes the rest. */
const AFTER_DECISION = [["hub"], ["message"], ["space"], ["space-files"], ["agent"], ["operations"], ["work"]] as const;

function failure(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

// ---- adapters to the existing decide routes ----------------------------------

/** 沉淀 → `POST /v1/project-knowledge/decision`, at the revision the person saw (or the current one). */
export async function decidePromotion(item: Of<"promotion">, decision: "approve" | "reject", revision?: number) {
  const seen = revision ?? (await queryClient.fetchQuery(spaceQueries.knowledgePromotion(item.project, item.promotionId))).promotion.revision;
  return spaceApi.decideKnowledgePromotion(item.project, item.promotionId, decision, seen);
}

/** 归档方案 → `POST /v1/reconciliation/decision` for the exact plan shown. S6 may switch to S3's session route. */
export function decidePlan(item: Of<"plan">, decision: "approve_exact" | "dismiss") {
  return agentKnowledgeApi.decide(item.runRef, {
    plan_digest: item.planDigest, decision, idempotency_key: crypto.randomUUID(),
  });
}

/**
 * 团队草案 → today: review the draft graph, then `POST /v1/team/draft-decision`
 * with the reviewed digest. S3 makes this a single decide path; S6 replaces the
 * body of this function and keeps its callers.
 */
export async function decideTeamDraft(item: Of<"draft">, decision: "approve" | "dismiss") {
  if (decision === "dismiss") return operationsApi.decideDraft(item.draftId, "dismiss");
  const review = await operationsApi.reviewDraftGraph(item.draftId);
  return operationsApi.decideDraft(item.draftId, "approve", "", review.review.review_digest);
}

// ---- cards -------------------------------------------------------------------

function Card({ item, children, detail }: {
  readonly item: ReviewItem; readonly children: ReactNode; readonly detail?: ReactNode;
}) {
  return <article className="oc-resource-review" data-kind={item.kind}>
    <span className="oc-resource-review__kind">{REVIEW_KIND_LABELS[item.kind]}</span>
    <p>{item.text}</p>
    {detail}
    <div className="oc-resource-review__actions">{children}</div>
  </article>;
}

function DecisionButtons({ busy, accept, reject, more, expanded, onMore }: {
  readonly busy: boolean; readonly accept: () => void; readonly reject: () => void;
  readonly more: string; readonly expanded: boolean; readonly onMore: () => void;
}) {
  return <>
    <button type="button" className="primary" disabled={busy} onClick={accept}>Accept</button>
    <button type="button" disabled={busy} onClick={reject}>Reject</button>
    <button type="button" aria-expanded={expanded} onClick={onMore}>{more}</button>
  </>;
}

function PromotionCard({ item }: { readonly item: Of<"promotion"> }) {
  const [open, setOpen] = useState(false);
  const detail = useQuery({ ...spaceQueries.knowledgePromotion(item.project, item.promotionId), enabled: open });
  const decide = useOperationMutation({
    mutationFn: (decision: "approve" | "reject") => decidePromotion(item, decision, detail.data?.promotion.revision),
    onSuccess: () => invalidateAfterReceipt(AFTER_DECISION),
  });
  return <Card item={item} detail={<>
    {open ? detail.isPending ? <p className="oc-resource-muted">正在读取改动…</p>
      : detail.data ? <pre className="oc-resource-review__body">{detail.data.draft?.content ?? detail.data.application_body ?? "没有可预览的正文。"}</pre>
      : <p role="alert">改动暂时读不到。</p> : null}
    {decide.isError ? <p role="alert">{failure(decide.error, "没有保存，请重试。")}</p> : null}
  </>}>
    <DecisionButtons busy={decide.isPending} accept={() => decide.mutate("approve")} reject={() => decide.mutate("reject")}
      more="看改动" expanded={open} onMore={() => setOpen((value) => !value)} />
  </Card>;
}

function PlanCard({ item }: { readonly item: Of<"plan"> }) {
  const [open, setOpen] = useState(false);
  const run = useQuery({ ...agentKnowledgeQueries.run(item.runRef), enabled: open });
  const decide = useOperationMutation({
    mutationFn: (decision: "approve_exact" | "dismiss") => decidePlan(item, decision),
    onSuccess: () => invalidateAfterReceipt(AFTER_DECISION),
  });
  const operations = run.data?.plan?.operations.filter((operation) => operation.action !== "skip_evidence") ?? [];
  return <Card item={item} detail={<>
    {open ? run.isPending ? <p className="oc-resource-muted">正在读取方案…</p>
      : run.data ? <ul className="oc-resource-review__lines">{operations.length ? operations.map((operation) => <li key={operation.operation_id}>
        {operation.action === "write_project_context" ? "写入项目资料" : "建立团队草案"}：{operation.reason}</li>) : <li>这一版没有要写入的改动。</li>}</ul>
      : <p role="alert">方案暂时读不到。</p> : null}
    {decide.isError ? <p role="alert">{failure(decide.error, "没有保存，请重试。")}</p> : null}
  </>}>
    <DecisionButtons busy={decide.isPending}
      accept={() => decide.mutate("approve_exact")} reject={() => decide.mutate("dismiss")}
      more="看方案" expanded={open} onMore={() => setOpen((value) => !value)} />
  </Card>;
}

function DraftCard({ item }: { readonly item: Of<"draft"> }) {
  const [open, setOpen] = useState(false);
  const decide = useOperationMutation({
    mutationFn: (decision: "approve" | "dismiss") => decideTeamDraft(item, decision),
    onSuccess: () => invalidateAfterReceipt(AFTER_DECISION),
  });
  return <Card item={item} detail={<>
    {open ? <ul className="oc-resource-review__lines"><li>{item.title}</li>{item.lines.map((line) => <li key={line}>{line}</li>)}</ul> : null}
    {decide.isError ? <p role="alert">{failure(decide.error, "没有保存，请重试。")}</p> : null}
  </>}>
    <DecisionButtons busy={decide.isPending} accept={() => decide.mutate("approve")} reject={() => decide.mutate("dismiss")}
      more="看改动" expanded={open} onMore={() => setOpen((value) => !value)} />
  </Card>;
}

function QuestionCard({ item }: { readonly item: Of<"question"> }) {
  const lease = useQuery(workQueries.lease(item.taskId));
  const question = lease.data?.lease?.question ?? null;
  const [answer, setAnswer] = useState("");
  const send = useOperationMutation({
    mutationFn: (text: string) => workApi.answerLease(item.taskId, text, question?.id),
    onSuccess: () => { setAnswer(""); return invalidateAfterReceipt(AFTER_DECISION); },
  });
  return <Card item={{ ...item, text: question?.text ?? item.text }} detail={<>
    {question?.options.length ? <div className="oc-resource-review__options">{question.options.map((option) =>
      <button type="button" key={option} disabled={send.isPending} onClick={() => send.mutate(option)}>{option}</button>)}</div> : null}
    <form className="oc-resource-review__answer" onSubmit={(event) => { event.preventDefault(); if (answer.trim()) send.mutate(answer); }}>
      <input aria-label="回答" value={answer} maxLength={2000} placeholder="在这里回答，或在 Agent 里直接告诉它"
        onChange={(event) => setAnswer(event.target.value)} />
    </form>
    {send.isError ? <p role="alert">{failure(send.error, "回答没有送达，请重试。")}</p> : null}
  </>}>
    <button type="button" className="primary" disabled={send.isPending || !answer.trim()} onClick={() => send.mutate(answer)}>回答</button>
  </Card>;
}

function ConfirmCard({ item }: { readonly item: Of<"confirm"> }) {
  const confirm = useOperationMutation({
    mutationFn: (approve: boolean) => hubApi.confirmWork(item.decisionId, approve),
    onSuccess: () => invalidateAfterReceipt(AFTER_DECISION),
  });
  return <Card item={item} detail={confirm.isError ? <p role="alert">{failure(confirm.error, "没有保存，请重试。")}</p> : null}>
    <button type="button" className="primary" disabled={confirm.isPending} onClick={() => confirm.mutate(true)}>确认</button>
    <button type="button" disabled={confirm.isPending} onClick={() => confirm.mutate(false)}>不做</button>
  </Card>;
}

/** One card for any kind; each calls its own existing route. */
export function ReviewCard({ item }: { readonly item: ReviewItem }) {
  switch (item.kind) {
    case "promotion": return <PromotionCard item={item} />;
    case "plan": return <PlanCard item={item} />;
    case "draft": return <DraftCard item={item} />;
    case "question": return <QuestionCard item={item} />;
    case "confirm": return <ConfirmCard item={item} />;
  }
}
