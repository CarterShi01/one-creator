import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import { operationsApi, operationsQueries, type GraphRevision, type GraphStatus } from "@/query";
import { HistoryTimeline } from "@/ui";
import { Dialog } from "@/ui/primitives";
import { errorText } from "./team-shared";

const STATE_LABEL: Record<string, string> = {
  active: "已生效",
  preparing: "发布中",
  desired: "等待发布",
  failed: "发布失败",
  not_serving: "未服务",
};

function stateLabel(status: GraphStatus): string {
  return STATE_LABEL[status.state] ?? status.state;
}

function DiffView({ from, to }: { readonly from: string; readonly to: string }) {
  const diff = useQuery(operationsQueries.graphDiff(from, to));
  if (diff.isPending) return <p aria-busy="true">正在比较 r{from} → r{to}…</p>;
  if ((diff.isError && diff.data === undefined)) return <p role="alert">{errorText(diff.error)}</p>;
  const groups = Object.entries(diff.data.diff).filter(([, entries]) => entries.length > 0);
  if (!groups.length) return <p>r{from} → r{to} 没有定义变化。</p>;
  return (
    <dl className="oc-m8-graph-diff" aria-label={`r${from} 到 r${to} 的差异`}>
      {groups.map(([group, entries]) => (
        <div key={group}>
          <dt>
            {group} · {entries.length}
          </dt>
          {entries.slice(0, 20).map((entry, index) => (
            <dd key={index}>
              <code>{JSON.stringify(entry).slice(0, 240)}</code>
            </dd>
          ))}
        </div>
      ))}
    </dl>
  );
}

/** C1/C5: governed Team graph versions (managed OC App only). */
export function TeamVersions() {
  const client = useQueryClient();
  const status = useQuery(operationsQueries.graphStatus());
  const managed = status.data?.mode === "managed";
  const history = useQuery(operationsQueries.graphHistory(managed));
  const [compare, setCompare] = useState<GraphRevision | null>(null);
  const [confirm, setConfirm] = useState<GraphRevision | null>(null);
  const revert = useMutation({
    mutationFn: (target: string) => operationsApi.graphRevert(target, `Cockpit revert to r${target}`),
    onSuccess: () => {
      setConfirm(null);
      void client.invalidateQueries({ queryKey: ["operations"] });
    },
  });
  if (status.isPending) return <div className="oc-m8-empty" aria-busy="true">正在读取 Team 版本…</div>;
  if ((status.isError && status.data === undefined)) return <p role="alert">{errorText(status.error)}</p>;
  if (!managed || !status.data) return <div className="oc-m8-empty">当前为静态 Team（未启用 managed graph），版本由代码发布管理。</div>;
  const revisions = history.data?.revisions ?? [];
  const previous = (revision: GraphRevision) => revisions[revisions.indexOf(revision) + 1];
  return (
    <>
      <div className="oc-m8-governance-state" role="status">
        <strong>
          {stateLabel(status.data)} · 已提交 r{status.data.committed_revision ?? "?"}
        </strong>
        <small>
          发布 epoch {status.data.serving_epoch ?? "—"}
          {status.data.last_error ? ` · 最近错误 ${status.data.last_error}` : ""}
        </small>
      </div>
      {confirm ? (
        <Dialog open className="oc-m8-confirm" role="alertdialog" title="确认回滚 Team 图" onOpenChange={(open) => { if (!open && !revert.isPending) setConfirm(null); }}>
          <strong>确认回滚到 r{confirm.revision}？</strong>
          <p>回滚是一次新的受治理提交：锁定区与屏障照常生效；Founder 确认后自动发布，Agent 只会得到提案。</p>
          <button type="button" onClick={() => setConfirm(null)}>
            取消
          </button>
          <button type="button" disabled={revert.isPending} onClick={() => revert.mutate(confirm.revision)}>
            确认回滚
          </button>
          {revert.isError ? <p role="alert">{errorText(revert.error)}</p> : null}
        </Dialog>
      ) : null}
      {(history.isError && history.data === undefined) ? <p role="alert">{errorText(history.error)}</p> : null}
      <HistoryTimeline label="Team 图版本" empty={history.isPending ? "正在读取版本记录…" : "还没有版本记录。"} items={revisions.map((revision) => ({
        id: revision.revision,
        label: `r${revision.revision} · ${revision.type}`,
        code: revision.definition_digest.slice(0, 19),
        title: revision.reason ?? "初始种子",
        current: revision.revision === history.data?.head,
        actions: <>
          {previous(revision) ? (
            <button type="button" onClick={() => setCompare(compare === revision ? null : revision)}>
              {compare === revision ? "收起差异" : "与上一版比较"}
            </button>
          ) : null}
          {revision.revision !== history.data?.head ? (
            <button type="button" disabled={revert.isPending} onClick={() => setConfirm(revision)}>
              回滚到此版本
            </button>
          ) : null}
        </>,
        children: compare === revision && previous(revision) ? <DiffView from={previous(revision)!.revision} to={revision.revision} /> : null,
      }))} />
      {revert.isError ? <p role="alert">{errorText(revert.error)}</p> : null}
    </>
  );
}
