import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { actorLabel, whenLabel } from "@/query";
import type { ActivityEntry } from "@/query";
import { changeHistoryApi, changeHistoryKeys } from "@/query/change-history.api";
import { CHANGE_STATUS_LABELS } from "@/query/views/change-history";
import type { ChangeDelta, ChangeOperation } from "@/query/views/change-history";
import { ResourceDiff } from "./resource-diff";
import "./change-history.css";

export interface LastCopy { readonly ref: string; readonly title: string; readonly object: string; readonly at: string }

const CHANGE_LABELS: Readonly<Record<string, string>> = { create: "新增", update: "修改", delete: "删除", move: "移动" };

function resourceLabel(delta: ChangeDelta): string {
  return delta.resourceRef.startsWith("project://") ? "项目元信息"
    : delta.resourceRef.startsWith("work://") ? "任务内容与状态"
      : delta.resourceRef.startsWith("team://") ? "团队定义" : "领域元信息";
}

function OperationActivity({ operation, self, receipt }: {
  readonly operation: ChangeOperation; readonly self: string; readonly receipt: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<ChangeDelta | null>(null);
  const detail = useQuery({
    queryKey: changeHistoryKeys.detail(operation.id),
    queryFn: ({ signal }) => changeHistoryApi.operation(operation.id, signal),
    enabled: open, staleTime: 5_000, retry: false,
  });
  const selectedDelta = selected ? detail.data?.deltas.find((delta) => delta.id === selected.id) ?? selected : null;
  return <article className="oc-change-operation" data-status={operation.status} data-receipt={receipt || undefined}>
    <button type="button" className="oc-change-operation__summary" aria-expanded={open} onClick={() => setOpen((value) => !value)}>
      <span className="oc-change-operation__heading"><strong>{operation.intent}</strong>
        <span className="oc-change-operation__status">{operation.source === "owner-commit" && operation.status === "completed"
          ? "已记录" : CHANGE_STATUS_LABELS[operation.status]}</span></span>
      <span className="oc-change-operation__byline">{["hand", "oauth_mcp"].includes(operation.credentialKind) ? "Agent · " : ""}
        {actorLabel(operation.actor, self)} · {whenLabel(operation.updatedAt)}
        {receipt ? " · 新改动" : ""}</span>
      <span className="oc-change-operation__byline">{operation.source === "single-call" ? "单调用记录 · " : ""}
        {operation.source === "owner-commit" ? "领域提交记录 · " : ""}
        {operation.resourceCount} 项资源 · {operation.mutationCount} 次原始写入
        {operation.noNetChange ? " · 无净变化" : operation.interleaved ? " · 含并发穿插" : ""}</span>
    </button>
    {open ? <div className="oc-change-operation__detail">
      {detail.isError ? <p role="alert">改动详情暂时不可读，或你已无权查看。<button type="button" onClick={() => void detail.refetch()}>重试</button></p>
        : detail.isPending ? <p role="status">正在读取改动证据…</p> : <>
          {detail.data.errors.map((error, index) => <p role="status" className="oc-change-warning" key={index}>
            {error.type}：{error.message}{error.committed ? "（部分业务已提交，不要盲目重复操作）" : ""}</p>)}
          {detail.data.deltas.length ? <ul className="oc-change-operation__resources">{detail.data.deltas.map((delta) => <li key={delta.id}>
            <button type="button" onClick={() => setSelected(delta)}><span>{CHANGE_LABELS[delta.change] ?? "改动"} </span>
              {delta.kind === "resource" ? <span>{resourceLabel(delta)}</span> : <code>{delta.path}</code>}
              {delta.target !== delta.path ? <> → <code>{delta.target}</code></> : null}
              {delta.netChange === "none" ? <small>无净变化</small> : delta.interleaved ? <small>并发分段 · {delta.segmentCount} 段</small> : null}
            </button>
          </li>)}</ul> : <p>没有确认的资源改动；失败与调用结果仍保留在记录中。</p>}
          <details className="oc-change-operation__evidence"><summary>原始版本证据（{detail.data.mutations.length}）</summary>
            <ol>{detail.data.mutations.map((mutation) => <li key={mutation.id}>
              <span>{mutation.op} · {mutation.state}</span><code>{mutation.path}</code>
              <code>{mutation.before ?? "不存在"} → {mutation.after ?? "不存在"}</code>
              <small>{mutation.historyId ?? "尚无完整历史关联"}</small>
            </li>)}</ol>
          </details>
        </>}
    </div> : null}
    {selectedDelta && !detail.isError ? <ResourceDiff key={selectedDelta.id} operationId={operation.id} delta={selectedDelta} onClose={() => setSelected(null)} /> : null}
  </article>;
}

export function ActivityRows({ entries, self, lastCopy }: {
  readonly entries: readonly ActivityEntry[]; readonly self: string; readonly lastCopy: LastCopy | null;
}) {
  return <div className="oc-change-activity">{entries.slice(0, 50).map((entry) => entry.operation
    ? <OperationActivity key={entry.key} operation={entry.operation} self={self} receipt={entry.receipt} />
    : <article className="oc-change-legacy" key={entry.key} data-receipt={entry.receipt || undefined}>
      <p><strong>{actorLabel(entry.actor, self)}</strong> {entry.summary}</p>
      <small>{entry.legacy ? "单次历史 · " : ""}{whenLabel(entry.at)}{entry.receipt ? " · 新改动" : ""}</small>
      {lastCopy && entry.receipt && entry.at >= lastCopy.at
        && entry.objects.some((object) => `${object.kind}:${object.id}` === lastCopy.object)
        ? <small>复制「{lastCopy.title}」之后收到</small> : null}
    </article>)}</div>;
}
