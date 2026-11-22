import { useState } from "react";
import type { TeamResourceDraft } from "@oc/contract/cockpit";
import type { SpacePage } from "@oc/contract/experience";
import { operationsApi, type TeamGraphReview } from "@/query";
import { AcquisitionDesk } from "./team-acquisition";
import { currentPatch, errorText, OperationShell, useTeamAction } from "./team-shared";
import { TeamVersions } from "./team-versions";
import { Dialog } from "@/ui/primitives";

interface LensProps {
  readonly page: SpacePage;
  readonly onNavigate: (href: string) => void;
}
type PendingAction = {
  label: string;
  explanation: string;
  review?: TeamGraphReview;
  run: () => Promise<Record<string, unknown>>;
};

export function BuildLens({ page, onNavigate, taskId = "" }: LensProps & { readonly taskId?: string }) {
  return (
    <OperationShell page={page} lens="build" onNavigate={onNavigate}>
      <AcquisitionDesk page={page} taskId={taskId} onNavigate={onNavigate} />
    </OperationShell>
  );
}

function DraftCard({ draft, busy, onNavigate, onDecide }: { readonly draft: TeamResourceDraft; readonly busy: boolean; readonly onNavigate: (href: string) => void; readonly onDecide: (decision: "approve" | "dismiss") => void }) {
  const concrete = draft.kind !== "team_suggestion";
  return (
    <article className="oc-m8-review-card">
      <header>
        <span>
          {draft.kind} · {draft.source || "draft"}
        </span>
        <code>{draft.draft_id}</code>
      </header>
      <div className="oc-m8-governance-state">
        <strong>待人工批准</strong>
        <small>尚未应用 Team 声明</small>
      </div>
      <h3>{draft.title}</h3>
      <p>{draft.reason}</p>
      {draft.effect ? <small>影响：{draft.effect}</small> : null}
      <div className="oc-m8-review-links">
        {draft.role ? (
          <button type="button" onClick={() => onNavigate(currentPatch({ obj: `role:${draft.role}` }))}>
            {draft.role} →
          </button>
        ) : null}
        {draft.project ? (
          <button type="button" onClick={() => onNavigate(`/cockpit?v=projects&obj=project:${encodeURIComponent(draft.project!)}`)}>
            {draft.project} →
          </button>
        ) : null}
      </div>
      {draft.targets.length ? (
        <details>
          <summary>目标与证据 · {draft.targets.length}</summary>
          {draft.targets.map((target, index) => (
            <code key={index}>{target.object_ref ?? target.path ?? target.layer ?? "unspecified"}</code>
          ))}
        </details>
      ) : null}
      <footer>
        <button type="button" disabled={busy || !concrete} title={concrete ? "审阅并批准精确 Graph 变更与发布" : "治理建议需要先展开成具体 Draft"} onClick={() => onDecide("approve")}>
          批准晋级
        </button>
        <button type="button" disabled={busy} onClick={() => onDecide("dismiss")}>
          驳回
        </button>
      </footer>
    </article>
  );
}

export function ReviewLens({ page, onNavigate }: LensProps) {
  const portal = page.team.portal!;
  const { mutation, receipt } = useTeamAction();
  const [pending, setPending] = useState<PendingAction | null>(null);
  const [reviewing, setReviewing] = useState("");
  const [reviewError, setReviewError] = useState("");
  const decide = async (draft: TeamResourceDraft, decision: "approve" | "dismiss") => {
    setReviewError("");
    if (decision === "approve") {
      setReviewing(draft.draft_id);
      try {
        const reviewed = await operationsApi.reviewDraftGraph(draft.draft_id);
        if (!reviewed.ok || !reviewed.review?.review_digest) throw new Error("Authority 没有返回可批准的精确 Graph 审查。");
        setPending({
          label: `批准 · ${draft.title}`,
          explanation: "这一次确认将批准下方精确 Graph 变更及其发布。Authority 会自动提交变更并请求发布；最终状态以批准回执为准。",
          review: reviewed.review,
          run: () => operationsApi.decideDraft(draft.draft_id, "approve", "Cockpit Next exact Graph review", reviewed.review.review_digest),
        });
      } catch (error) {
        setReviewError(errorText(error));
      } finally {
        setReviewing("");
      }
      return;
    }
    setPending({
      label: `驳回 · ${draft.title}`,
      explanation: "Draft 将被驳回并保留审计结果。",
      run: () => operationsApi.decideDraft(draft.draft_id, decision, "Cockpit Next review"),
    });
  };
  const healthTarget = (kind: string, name: string): string | null => {
    if (kind === "orphan" && portal.resources.some((item) => item.name === name)) return `team-resource:${name}`;
    if (kind !== "orphan" && portal.roster.some((item) => item.name === name)) return `role:${name}`;
    return null;
  };

  return (
    <OperationShell page={page} lens="review" onNavigate={onNavigate}>
      <header>
        
        <h2>从候选判断到声明治理</h2>
        <p>来源证据由 Agent 知识同步进入 Team Draft；人工 Draft 与结构体检各自保留动作边界。</p>
        <a
          href="/cockpit?v=agent&agent_view=knowledge"
          onClick={(event) => {
            event.preventDefault();
            onNavigate("/cockpit?v=agent&agent_view=knowledge");
          }}
        >
          知识同步
        </a>
      </header>
      {pending ? (
        <Dialog open className="oc-m8-confirm" role="alertdialog" title="确认团队治理动作" onOpenChange={(open) => { if (!open && !mutation.isPending) setPending(null); }}>
          <strong>确认 {pending.label}？</strong>
          <p>{pending.explanation}</p>
          {pending.review ? (
            <dl>
              <dt>精确 Graph 审查</dt>
              <dd><code>{pending.review.review_digest}</code></dd>
              <dt>业务对象</dt>
              <dd><code>{pending.review.subject_digest}</code></dd>
              <dt>发布请求</dt>
              <dd><code>{pending.review.release_digest}</code></dd>
              <dt>变更摘要</dt>
              <dd><code>{JSON.stringify(pending.review.evaluation)}</code></dd>
            </dl>
          ) : null}
          <button type="button" onClick={() => setPending(null)}>
            取消
          </button>
          <button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate(pending, { onSuccess: () => setPending(null) })}>
            确认写入
          </button>
          {mutation.isError ? <p role="alert">{errorText(mutation.error)}</p> : null}
        </Dialog>
      ) : null}
      {reviewError ? <p role="alert">{reviewError}</p> : null}
      <div className="oc-m8-governance-flow">
        <section aria-labelledby="team-drafts-title">
          <header>
            <div>
              <span>01 · TEAM DRAFTS</span>
              <h3 id="team-drafts-title">人工审核</h3>
            </div>
            <strong>{portal.drafts?.length ?? 0}</strong>
          </header>
          <p>Draft 可批准或驳回；批准前生成精确 Graph 审查，一次确认覆盖提交与发布请求。</p>
          {portal.drafts?.length ? portal.drafts.map((draft) => <DraftCard key={draft.draft_id} draft={draft} busy={mutation.isPending || reviewing === draft.draft_id} onNavigate={onNavigate} onDecide={(decision) => decide(draft, decision)} />) : <div className="oc-m8-empty">没有待审核 Draft。</div>}
        </section>
        <section aria-labelledby="team-health-title">
          <header>
            <div>
              <span>02 · STRUCTURAL HEALTH</span>
              <h3 id="team-health-title">结构体检</h3>
            </div>
            <strong>{portal.health.length}</strong>
          </header>
          <p>孤儿能力与过薄职责属于门户结构问题；进入对象后再定位声明。</p>
          {portal.health.length ? (
            portal.health.map((item) => {
              const target = healthTarget(item.kind, item.name);
              return (
                <button key={`${item.kind}:${item.name}`} type="button" className="oc-m8-health-row" data-severity={item.severity} disabled={!target} onClick={() => target && onNavigate(currentPatch({ obj: target }))}>
                  <span>
                    {item.kind} · {item.severity}
                  </span>
                  <strong>{item.name}</strong>
                  <small>{item.detail}</small>
                  {target ? <em>打开对象 →</em> : <em>门户对象不可见</em>}
                </button>
              );
            })
          ) : (
            <div className="oc-m8-empty">体检无异常。</div>
          )}
        </section>
        <section aria-labelledby="team-versions-title">
          <header>
            <div>
              <span>03 · GRAPH VERSIONS</span>
              <h3 id="team-versions-title">版本与回滚</h3>
            </div>
          </header>
          <p>managed Team 的每次提交都有版本；可比较差异，回滚为一次新的受治理提交。</p>
          <TeamVersions />
        </section>
      </div>
      {mutation.isError ? <p role="alert">{errorText(mutation.error)}</p> : null}
      {receipt ? (
        <p className="oc-m8-receipt" role="status">
          {receipt}
        </p>
      ) : null}
    </OperationShell>
  );
}
