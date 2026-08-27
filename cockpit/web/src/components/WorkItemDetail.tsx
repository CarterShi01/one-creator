import { useEffect, useState } from "react";
import { AlertTriangle, ArrowLeft, CheckCircle2, GitBranch, LayoutGrid, ListChecks,
  MessageSquareWarning, PencilLine, ShieldCheck, XCircle } from "lucide-react";
import type { Ref } from "../../../contract/cockpit";
import type { CardGraph } from "../../../contract/board";
import type { WorkItemProjection } from "../../../contract/work-item";
import { DomainHeading } from "./DomainBits";
import { EmptyState } from "./States";
import { RefLink } from "./RefLink";
import { WorkItemLabels } from "./WorkItemLabels";
import { CardGraphView } from "./CardGraphView";
import { WORK_ITEM_ARCHIVE_DIMENSIONS, WORK_ITEM_DECISION_DIMENSIONS } from "../work-item-labels";
import { BoardCardDrawer } from "./BoardCardDrawer";
import { graphFor } from "../board-scope";
import { absoluteTime } from "../clock";
import { ApiError, acceptWorkItem, acknowledgeWorkItemLedger, cancelWorkItem,
  requestWorkItemRevision, updateWorkItem } from "../api";

const BUSINESS_LABEL: Record<WorkItemProjection["business_status"], string> = {
  active: "业务进行中",
  accepted: "已整体验收",
  canceled: "已取消",
};

const EXECUTION_LABEL: Record<WorkItemProjection["execution_state"], string> = {
  pending: "Root 绑定中",
  ready: "待启动",
  running: "执行中",
  blocked: "执行阻塞",
  "awaiting-acceptance": "待整体验收",
  completed: "执行完成",
  canceled: "执行取消",
  unknown: "执行未知",
};

const LEDGER_LABEL: Record<NonNullable<WorkItemProjection["ledger"]>[number]["verdict"], string> = {
  met: "已满足",
  shifted: "判据已变更",
  broken: "判据未满足",
  new: "新的修改要求",
};

function exceptionLabel(item: WorkItemProjection["exceptions"][number]): string {
  switch (item.kind) {
    case "binding-failed": return "Root Card 绑定失败";
    case "graph-unavailable": return "执行图暂不可用";
    case "blocked-cards": return `${item.count} 张 Card 阻塞`;
    case "graph-truncated": return "执行计数不完整";
    case "unknown-card-status": return `${item.count} 张 Card 状态未知`;
  }
}

function receiptRef(value: unknown, label: string): Ref | null {
  if (!value || typeof value !== "object") return null;
  const ref = (value as { ref?: unknown }).ref;
  return typeof ref === "string" && ref.trim() ? { label, href: ref } : null;
}

function errorDetail(value: unknown): string | null {
  if (typeof value === "string" && value.trim()) return value;
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const object = value as Record<string, unknown>;
  return errorDetail(object.detail) ?? errorDetail(object.error);
}

function workItemActionError(error: unknown): string {
  if (!(error instanceof ApiError)) return error instanceof Error ? error.message : String(error);
  if (error.status === 409) return "这条工作已被其他操作更新，请刷新后再试。";
  if (error.status === 403) return "你可以查看这条工作，但修改、验收和取消由所有者完成。";
  if (error.status === 503 || error.status === 0) return "工作项服务暂时不可达；本次操作没有落账。";
  return errorDetail(error.detail) ?? error.message;
}

export function WorkItemDetail({ item, graphs, onBack, canWrite, onChanged, onOpenBoard }: {
  item: WorkItemProjection | null;
  graphs?: CardGraph[] | null;
  onBack: () => void;
  canWrite: boolean;
  onChanged: () => void;
  /** Drills down into this work item's own board. */
  onOpenBoard?: (workitemId: string) => void;
}) {
  const [selectedCard, setSelectedCard] = useState<string | null>(null);
  const [busy, setBusy] = useState<"accept" | "cancel" | "ack" | "revise" | "update" | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionNote, setActionNote] = useState<string | null>(null);
  const [actionReceipt, setActionReceipt] = useState<Ref | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [editing, setEditing] = useState(false);
  const [revising, setRevising] = useState(false);
  const [revisionFeedback, setRevisionFeedback] = useState("");
  const [title, setTitle] = useState(item?.title ?? "");
  const [objective, setObjective] = useState(item?.objective ?? "");
  const [success, setSuccess] = useState((item?.success ?? []).join("\n"));
  const [constraints, setConstraints] = useState((item?.constraints ?? []).join("\n"));

  useEffect(() => {
    setTitle(item?.title ?? "");
    setObjective(item?.objective ?? "");
    setSuccess((item?.success ?? []).join("\n"));
    setConstraints((item?.constraints ?? []).join("\n"));
    setEditing(false);
    setRevising(false);
    setRevisionFeedback("");
    setConfirmCancel(false);
  }, [item?.id, item?.revision, item?.title, item?.objective, item?.success, item?.constraints]);
  // A successful control call can refresh the item's CAS revision. Do not
  // erase its outcome merely because that refresh arrived: the receipt is
  // the proof the person needs after pressing a consequential button. A
  // different WorkItem, however, must start with a clean action surface.
  useEffect(() => {
    setActionError(null);
    setActionNote(null);
    setActionReceipt(null);
  }, [item?.id]);
  const back = (
    <button type="button" className="oc-btn" onClick={onBack}>
      <ArrowLeft size={14} aria-hidden />工作列表
    </button>
  );
  if (!item) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="工作项详情" actions={back} />
        <EmptyState icon={ListChecks} tone="bad" title="这条工作项不在当前投影中" hint="它可能不可见，或 WorkItem Store 暂不可达。" action={back} />
      </section>
    );
  }

  const current = item;
  const graph = graphFor(item, graphs);
  const roles = item.current_roles?.map((role) => role.label).join("、") || "不可知";
  const hands = item.current_hands == null ? "不可知" : item.current_hands.map((hand) => hand.label).join("、") || "无";
  const summary = item.execution_summary;
  const writable = canWrite && item.business_status === "active" && item.revision != null;
  const unresolved = (item.ledger ?? []).map((entry, index) => ({ entry, index }))
    .filter(({ entry }) => (entry.verdict === "broken" || entry.verdict === "new") && !entry.acked);
  const artifactIndex = item.work_unit ? `${item.work_unit.href}/artifact-index.yaml` : null;
  const acceptanceReady = item.execution_state === "awaiting-acceptance"
    && item.execution_summary.complete
    && (item.execution_summary.blocked ?? 0) === 0
    && (item.execution_summary.running ?? 0) === 0
    && (item.execution_summary.ready ?? 0) === 0;

  async function runAction(kind: "accept" | "cancel" | "ack" | "revise" | "update") {
    if (current.revision == null) return;
    const workitemRef = current.ref
      ?? `${current.project.href.replace(/^project:/, "workitem:")}/${current.id}`;
    setBusy(kind);
    setActionError(null);
    setActionNote(null);
    setActionReceipt(null);
    try {
      if (kind === "accept") {
        if (!artifactIndex) throw new Error("Work Unit 尚未就绪，不能安全验收");
        const result = await acceptWorkItem(current.id, {
          workitem_ref: workitemRef, expected_revision: current.revision,
          artifact_index_ref: artifactIndex,
        });
        setActionReceipt(receiptRef(result.receipt, "验收收据"));
        setActionNote(result.receipt
          ? "已接受结果，验收收据已落账。"
          : "已接受结果；正在刷新业务状态与验收收据。");
      } else if (kind === "cancel") {
        const result = await cancelWorkItem(current.id, { workitem_ref: workitemRef, expected_revision: current.revision });
        setActionReceipt(receiptRef(result.receipt, "取消收据"));
        setActionNote(result.receipt
          ? "工作项已取消，取消收据已落账。"
          : "工作项已取消，执行子图将以权威返回为准。");
      } else if (kind === "ack") {
        await acknowledgeWorkItemLedger(current.id, {
          workitem_ref: workitemRef, expected_revision: current.revision,
          indexes: unresolved.map(({ index }) => index),
        });
        setActionNote("已确认这些问题得到处理；正在刷新决策记录。");
      } else if (kind === "revise") {
        await requestWorkItemRevision(current.id, {
          workitem_ref: workitemRef, expected_revision: current.revision,
          feedback: revisionFeedback.trim(),
        });
        setActionNote("修改要求已写入工作项 Ledger；验收会保持阻断，直到该问题被确认处理。");
        setRevising(false);
        setRevisionFeedback("");
      } else {
        const lines = (value: string) => value.split("\n").map((line) => line.trim()).filter(Boolean);
        await updateWorkItem(current.id, {
          workitem_ref: workitemRef, expected_revision: current.revision,
          title: title.trim(), objective: objective.trim(),
          success_criteria: lines(success), constraints: lines(constraints),
        });
        setActionNote("工作范围已更新。");
        setEditing(false);
      }
      setConfirmCancel(false);
      onChanged();
    } catch (error) {
      setActionError(workItemActionError(error));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="grid gap-5">
      <DomainHeading title="工作项详情" actions={back} />
      <header className="grid gap-2 border-b pb-4" style={{ borderColor: "var(--line)" }}>
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="m-0 text-[18px] font-semibold" style={{ color: "var(--ink)" }}>{item.title}</h2>
          <span className="oc-tag">{BUSINESS_LABEL[item.business_status]}</span>
          <span className="oc-tag">{EXECUTION_LABEL[item.execution_state]}</span>
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px]" style={{ color: "var(--muted)" }}>
          <span className="mono break-all">WorkItem:{item.id}</span><span>{item.project.label}</span>
          <span>当前 Role:{roles}</span><span>当前 Hand:{hands}</span>
          <span>协调:{item.coordinator_role?.label ?? "无"}</span>
          {item.updated_at && <time dateTime={item.updated_at}>{item.updated_at}</time>}
        </div>
        <WorkItemLabels labels={item.labels} only={WORK_ITEM_DECISION_DIMENSIONS} ariaLabel="工作项决策维度" />
        <WorkItemLabels labels={item.labels} only={WORK_ITEM_ARCHIVE_DIMENSIONS} withTags ariaLabel="工作项归档维度" />
      </header>

      <section className="grid gap-2" aria-label="工作项目标">
        <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>目标</h3>
        <p className="m-0 text-sm leading-6" style={{ color: "var(--ink)" }}>{item.objective || "源未提供 objective"}</p>
      </section>

      <section className="grid gap-2" aria-label="执行摘要">
        <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>执行摘要</h3>
        <div className="flex flex-wrap gap-2">
          <Count label="全部" value={summary.total} /><Count label="完成" value={summary.done} />
          <Count label="运行" value={summary.running} /><Count label="阻塞" value={summary.blocked} />
          <Count label="待启动" value={summary.ready} />
          {!summary.complete && <span className="oc-tag" style={{ color: "var(--warn)", borderColor: "var(--warn)" }}>计数不完整</span>}
        </div>
        {item.exceptions.map((entry) => (
          <p key={entry.kind} className="m-0 text-xs" style={{ color: "var(--warn)" }}>{exceptionLabel(entry)}</p>
        ))}
      </section>

      <div className="grid gap-5 md:grid-cols-2">
        <StringList title="成功判据" values={item.success} />
        <StringList title="约束" values={item.constraints} />
      </div>

      <section className="grid gap-3 rounded-xl border p-4" aria-label="人的控制动作"
        style={{ borderColor: "var(--line)", background: "var(--paper-raised)" }}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="grid gap-1">
            <div className="flex items-center gap-2">
              <ShieldCheck size={15} aria-hidden />
              <h3 className="m-0 text-[13px] font-semibold" style={{ color: "var(--ink)" }}>业务控制</h3>
            </div>
            <p className="m-0 text-xs leading-5" style={{ color: "var(--muted)" }}>
              Card 完成不等于业务完成。接受结果会再次检查根步骤、Artifact Index 与未解决问题。
            </p>
          </div>
          <span className="oc-tag">版本 {item.revision ?? "不可写"}</span>
        </div>

        {!canWrite && (
          <p className="m-0 rounded-lg border px-3 py-2 text-xs leading-5"
            style={{ borderColor: "var(--line)", color: "var(--muted)" }}>
            只读：这条工作归 {item.created_by?.label ?? "另一位成员"} 所有。你可以跟踪进展与结果，修改、验收和取消由所有者完成。
          </p>
        )}

        {unresolved.length > 0 && (
          <div className="grid gap-2 rounded-lg border px-3 py-2"
            style={{ borderColor: "var(--warn)", color: "var(--warn)" }}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="flex items-center gap-2 text-xs"><AlertTriangle size={14} aria-hidden />
                {unresolved.length} 条未解决问题阻断验收。</span>
              <button type="button" className="oc-btn" disabled={!writable || busy !== null}
                onClick={() => void runAction("ack")}>
                {busy === "ack" ? "确认中…" : "确认已处理"}
              </button>
            </div>
            <ul className="m-0 grid gap-1 pl-5 text-xs">
              {unresolved.map(({ entry, index }) => <li key={`${entry.ref}:${index}`}>{entry.one_line}</li>)}
            </ul>
          </div>
        )}

        <LedgerHistory entries={item.ledger ?? []} />

        {actionError && <p role="alert" className="m-0 text-xs" style={{ color: "var(--bad)" }}>{actionError}</p>}
        {actionNote && (
          <div role="status" className="flex flex-wrap items-center gap-2 text-xs" style={{ color: "var(--ok)" }}>
            <span>{actionNote}</span>
            {actionReceipt && <RefLink refItem={actionReceipt} />}
          </div>
        )}

        <div className="flex flex-wrap gap-2">
          <button type="button" className="oc-btn action-primary" disabled={!writable || !artifactIndex || !acceptanceReady || busy !== null || unresolved.length > 0}
            onClick={() => void runAction("accept")} title={!artifactIndex ? "Work Unit 尚未就绪" : !acceptanceReady ? "执行尚未全部完成" : "按业务验收门检查并接受结果"}>
            <CheckCircle2 size={14} aria-hidden />{busy === "accept" ? "验收中…" : "接受结果"}
          </button>
          <button type="button" className="oc-btn" disabled={!writable || busy !== null}
            onClick={() => { setEditing((value) => !value); setRevising(false); }}>
            <PencilLine size={14} aria-hidden />修改目标与判据
          </button>
          <button type="button" className="oc-btn" disabled={!writable || busy !== null}
            onClick={() => { setRevising((value) => !value); setEditing(false); }}>
            <MessageSquareWarning size={14} aria-hidden />要求修改
          </button>
          {!confirmCancel ? (
            <button type="button" className="oc-btn" disabled={!writable || busy !== null}
              onClick={() => setConfirmCancel(true)}>
              <XCircle size={14} aria-hidden />取消工作
            </button>
          ) : (
            <div className="flex flex-wrap items-center gap-2 rounded-lg border px-2 py-1.5" style={{ borderColor: "var(--bad)" }}>
              <span className="text-xs" style={{ color: "var(--bad)" }}>将先取消执行子图，再关闭业务工作项。</span>
              <button type="button" className="oc-btn" disabled={busy !== null} onClick={() => void runAction("cancel")}>{busy === "cancel" ? "取消中…" : "确认取消"}</button>
              <button type="button" className="oc-btn" disabled={busy !== null} onClick={() => setConfirmCancel(false)}>返回</button>
            </div>
          )}
        </div>

        {editing && (
          <form className="grid gap-3 border-t pt-3" style={{ borderColor: "var(--line)" }}
            onSubmit={(event) => { event.preventDefault(); void runAction("update"); }}>
            <label className="grid gap-1 text-xs"><span>标题</span>
              <input className="oc-input" value={title} maxLength={160} required onChange={(event) => setTitle(event.target.value)} />
            </label>
            <label className="grid gap-1 text-xs"><span>目标</span>
              <textarea className="oc-input min-h-24" value={objective} maxLength={8000} required onChange={(event) => setObjective(event.target.value)} />
            </label>
            <div className="grid gap-3 md:grid-cols-2">
              <label className="grid gap-1 text-xs"><span>成功判据（每行一条）</span>
                <textarea className="oc-input min-h-28" value={success} required onChange={(event) => setSuccess(event.target.value)} />
              </label>
              <label className="grid gap-1 text-xs"><span>约束（每行一条）</span>
                <textarea className="oc-input min-h-28" value={constraints} onChange={(event) => setConstraints(event.target.value)} />
              </label>
            </div>
            <div className="flex gap-2">
              <button type="submit" className="oc-btn action-primary" disabled={busy !== null}>{busy === "update" ? "保存中…" : "保存变更"}</button>
              <button type="button" className="oc-btn" disabled={busy !== null} onClick={() => setEditing(false)}>放弃编辑</button>
            </div>
          </form>
        )}
        {revising && (
          <form className="grid gap-3 border-t pt-3" style={{ borderColor: "var(--line)" }}
            onSubmit={(event) => { event.preventDefault(); void runAction("revise"); }}>
            <label className="grid gap-1 text-xs"><span>需要改什么</span>
              <textarea className="oc-input min-h-24" value={revisionFeedback} maxLength={600} required
                placeholder="写清缺口、预期结果或需要补充的证据"
                onChange={(event) => setRevisionFeedback(event.target.value)} />
            </label>
            <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
              这会追加一条不可覆盖的问题记录，并阻断验收；它不会把“最后一张 Card 完成”冒充为业务接受。
            </p>
            <div className="flex gap-2">
              <button type="submit" className="oc-btn action-primary" disabled={busy !== null || !revisionFeedback.trim()}>
                {busy === "revise" ? "提交中…" : "提交修改要求"}
              </button>
              <button type="button" className="oc-btn" disabled={busy !== null} onClick={() => setRevising(false)}>返回</button>
            </div>
          </form>
        )}
      </section>

      <section className="grid gap-2" aria-label="Context 与正式产物">
        <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>Context 与正式产物</h3>
        <div className="flex flex-wrap gap-2">
          {item.work_unit && <RefLink refItem={item.work_unit} />}
          {item.artifact_index && <RefLink refItem={item.artifact_index} />}
          {!item.work_unit && !item.artifact_index && <span className="text-xs" style={{ color: "var(--muted)" }}>暂无</span>}
        </div>
      </section>

      <PolicyRefs item={item} />

      <section className="grid gap-2 border-t pt-3" aria-label="Card 执行边界" style={{ borderColor: "var(--line)" }}>
        <div className="flex items-center gap-2"><GitBranch size={14} aria-hidden /><h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>Card 执行</h3></div>
        <p className="m-0 text-xs leading-5" style={{ color: "var(--muted)" }}>细粒度步骤与依赖图由执行层管理；这里保留业务目标、验收和人的最终控制权。</p>
        <div className="flex flex-wrap gap-2">
          {/*
            an in-page drill-down entry point. Not rendered when the root
            card is null — that means binding isn't complete yet (or the
            current identity can't see this field), and clicking through
            would land on an empty board that reads as "this work has no
            cards." Fail-soft: one fewer button rather than a false answer.
          */}
          {onOpenBoard && item.root_card && (
            <button type="button" className="oc-btn" onClick={() => onOpenBoard(item.id)}
              title="在看板中查看这个工作项的卡">
              <LayoutGrid size={13} aria-hidden />在看板中查看
            </button>
          )}
          {item.execution_surface && <RefLink refItem={item.execution_surface} />}{item.root_card && <RefLink refItem={item.root_card} />}
        </div>
      </section>

      {graph && (
        <section className="grid gap-2" aria-label="执行子图">
          <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>执行子图</h3>
          <CardGraphView graph={graph} onOpenCard={(card) => setSelectedCard(card.id)} />
        </section>
      )}
      {selectedCard && graph && (
        <BoardCardDrawer
          board={graph.board}
          cardId={selectedCard}
          canWrite={canWrite}
          onClose={() => setSelectedCard(null)}
          onChanged={onChanged}
        />
      )}
    </section>
  );
}

function Count({ label, value }: { label: string; value: number | null }) {
  return <span className="oc-tag">{label} <span className="mono">{value ?? "—"}</span></span>;
}

function LedgerHistory({ entries }: { entries: NonNullable<WorkItemProjection["ledger"]> }) {
  return (
    <section className="grid gap-2 border-t pt-3" aria-labelledby="ledger-history-title" style={{ borderColor: "var(--line)" }}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 id="ledger-history-title" className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>
          决策记录
        </h4>
        <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>{entries.length} 条</span>
      </div>
      {entries.length === 0 ? (
        <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>暂无判据变更或修改要求。</p>
      ) : (
        <ol className="m-0 grid list-none gap-2 p-0">
          {entries.map((entry, index) => {
            const blocksAcceptance = (entry.verdict === "broken" || entry.verdict === "new") && !entry.acked;
            return (
              <li key={`${entry.ref}:${entry.at}:${index}`} className="grid gap-1.5 rounded-lg border px-3 py-2.5"
                style={{ borderColor: blocksAcceptance ? "var(--warn)" : "var(--line)", background: "var(--panel2)" }}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="oc-tag" style={{ color: blocksAcceptance ? "var(--warn)" : "var(--ink-dim)" }}>
                    {LEDGER_LABEL[entry.verdict]}
                  </span>
                  {(entry.verdict === "broken" || entry.verdict === "new") && (
                    <span className="text-[11px]" style={{ color: blocksAcceptance ? "var(--warn)" : "var(--ok)" }}>
                      {entry.acked ? "已确认处理" : "待处理 · 阻断验收"}
                    </span>
                  )}
                  {entry.at && <time className="mono ml-auto text-[10px]" dateTime={entry.at} style={{ color: "var(--muted)" }}>{absoluteTime(entry.at)}</time>}
                </div>
                <p className="m-0 text-xs leading-5" style={{ color: "var(--ink)" }}>{entry.one_line}</p>
                {(entry.evidence_ref || entry.card_ref) && (
                  <div className="flex flex-wrap gap-2">
                    {entry.evidence_ref && <RefLink refItem={{ label: "证据", href: entry.evidence_ref }} />}
                    {entry.card_ref && <RefLink refItem={{ label: "执行卡", href: entry.card_ref }} />}
                  </div>
                )}
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}

function StringList({ title, values }: { title: string; values: string[] | null }) {
  return (
    <section className="grid gap-2" aria-label={title}>
      <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>{title}</h3>
      {values == null && <span className="text-xs" style={{ color: "var(--muted)" }}>源未提供</span>}
      {values?.length === 0 && <span className="text-xs" style={{ color: "var(--muted)" }}>无</span>}
      {values && values.length > 0 && <ul className="m-0 grid gap-1.5 pl-5 text-sm" style={{ color: "var(--ink)" }}>{values.map((value) => <li key={value}>{value}</li>)}</ul>}
    </section>
  );
}

function RefGroup({ label, values }: { label: string; values: Ref[] | null }) {
  if (values == null) return null;
  return (
    <div className="grid gap-1">
      <span className="oc-eyebrow">{label}</span>
      <div className="flex flex-wrap gap-2">
        {values.length ? values.map((value) => <RefLink key={value.href} refItem={value} />) : <span className="text-xs" style={{ color: "var(--muted)" }}>无</span>}
      </div>
    </div>
  );
}

function PolicyRefs({ item }: { item: WorkItemProjection }) {
  return (
    <section className="grid gap-2" aria-label="执行约束">
      <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>执行约束</h3>
      <RefGroup label="必需 Role" values={item.required_roles} />
      <RefGroup label="允许 Role" values={item.allowed_roles} />
      <RefGroup label="优先 Hand" values={item.preferred_hands} />
      <RefGroup label="允许 Hand" values={item.allowed_hands} />
      {item.workflow && <RefLink refItem={item.workflow} />}
    </section>
  );
}
