import type { MobileNextWorkItem, MobileNextWorkPage } from "@oc/contract/mobile-next";
import type { TaskDagPage } from "@oc/contract/task";
import type { Lease } from "@oc/contract/work-dispatch";
import { dispatchOverview } from "./dispatch";
import { taskDag } from "./project-tasks";
import type { OcReader } from "./reader";

/** Held leases (`GET /v1/work/dispatch` → `held`) grouped under their root affairs. */
export async function mobileNextWorkPage(
  held: readonly Lease[],
  readDag: (project: string, taskId: string) => Promise<TaskDagPage>,
  observedAt: string = new Date().toISOString(),
): Promise<MobileNextWorkPage> {
  const open = held.filter((lease) => lease.state === "active" || lease.state === "waiting_human");
  const dags = await Promise.all(open.map(async (lease) => {
    try { return { lease, dag: await readDag(lease.project, lease.task_id) }; }
    catch { return { lease, dag: null }; }
  }));
  const grouped = new Map<string, { item: MobileNextWorkItem; rank: number }>();
  for (const { lease, dag } of dags) {
    if (!dag) continue;
    const root = dag.cards.find((card) => card.id === dag.root_id);
    if (!root) continue;
    const key = `${lease.project}:${root.id}`;
    const status: MobileNextWorkItem["status"] = lease.state === "waiting_human" ? "waiting_human" : "active";
    const rank = status === "waiting_human" ? 2 : 1;
    const updatedAt = lease.last_progress?.at ?? lease.updated_at;
    const previous = grouped.get(key);
    const useLease = !previous || rank > previous.rank
      || (rank === previous.rank && updatedAt > (previous.item.updated_at ?? ""));
    const taskIds = useLease
      ? [lease.task_id, ...(previous?.item.active_task_ids ?? []).filter((id) => id !== lease.task_id)]
      : [...previous.item.active_task_ids, lease.task_id];
    grouped.set(key, {
      rank: Math.max(rank, previous?.rank ?? 0),
      item: useLease ? {
        project: lease.project, root_task_id: root.id, title: root.title || `Task ${root.id}`,
        status, agent: lease.holder.label || lease.holder.agent || null,
        progress: lease.last_progress?.summary ?? null, updated_at: updatedAt, active_task_ids: taskIds,
      } : { ...previous.item, active_task_ids: taskIds },
    });
  }
  const resolved = dags.filter((item) => item.dag !== null).length;
  const graphAvailability = resolved === dags.length ? "available" : resolved ? "partial" : "unavailable";
  return {
    schema_version: "oc.mobile-next-work/2", observed_at: observedAt,
    partial: graphAvailability !== "available",
    sources: {
      dispatch: { availability: "available" },
      task_graph: { availability: graphAvailability, ...(graphAvailability === "available" ? {} : { detail: "部分被持有的 Task 未能解析到所属的完整任务" }) },
    },
    items: [...grouped.values()].map((entry) => entry.item).sort((left, right) => {
      const priority = { waiting_human: 2, active: 1 } as const;
      return priority[right.status] - priority[left.status] || (right.updated_at ?? "").localeCompare(left.updated_at ?? "");
    }),
  };
}

export async function mobileNextWork(reader: OcReader, signal?: AbortSignal): Promise<MobileNextWorkPage> {
  const dispatch = await dispatchOverview(reader, "", signal);
  return mobileNextWorkPage(dispatch.held, async (project, taskId) => taskDag(project, await reader.get(
    `/v1/work/dag?project=${encodeURIComponent(project)}&task_id=${encodeURIComponent(taskId)}&limit=100`, signal,
  )), dispatch.observed_at);
}
