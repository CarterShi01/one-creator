import type { MobileNextWorkItem, MobileNextWorkPage } from "../../contract/mobile-next.js";
import type { RuntimeCenterPage } from "../../contract/runtime-center.js";
import type { TaskDagPage } from "../../contract/task.js";

interface Candidate {
  readonly project: string;
  readonly taskId: string;
  readonly status: MobileNextWorkItem["status"];
  readonly machine: string | null;
  readonly agent: string | null;
  readonly updatedAt: string | null;
}

function activeCandidates(runtime: RuntimeCenterPage): Candidate[] {
  const candidates: Candidate[] = [];
  for (const session of runtime.sessions) {
    if (session.context.kind !== "task" || !session.context.project || !session.context.task_id || session.category === "completed") continue;
    candidates.push({
      project: session.context.project, taskId: session.context.task_id,
      status: session.category === "waiting_human" || session.pending_elicitations > 0 ? "waiting_human" : session.category === "failed" ? "blocked" : "active",
      machine: session.machine_name ?? session.machine_ref, agent: session.agent_name ?? session.agent_ref,
      updatedAt: session.updated_at == null ? null : new Date(session.updated_at).toISOString(),
    });
  }
  for (const attempt of runtime.attempts) {
    if (attempt.outcome === "succeeded") continue;
    candidates.push({
      project: attempt.project, taskId: attempt.task_id,
      status: attempt.outcome === "waiting_human" ? "waiting_human" : attempt.outcome === "blocked" ? "blocked" : "active",
      machine: attempt.resolved_machine_ref, agent: attempt.resolved_agent_ref ?? attempt.resolved_agent_harness,
      updatedAt: attempt.updated_at,
    });
  }
  return candidates;
}

/** Converts runtime activity to root affairs. The caller supplies an authorized DAG reader. */
export async function mobileNextWorkPage(
  runtime: RuntimeCenterPage,
  readDag: (project: string, taskId: string) => Promise<TaskDagPage>,
): Promise<MobileNextWorkPage> {
  const candidates = activeCandidates(runtime);
  const dags = await Promise.all(candidates.map(async (candidate) => {
    try { return { candidate, dag: await readDag(candidate.project, candidate.taskId) }; }
    catch { return { candidate, dag: null }; }
  }));
  const grouped = new Map<string, { item: MobileNextWorkItem; rank: number }>();
  for (const { candidate, dag } of dags) {
    if (!dag) continue;
    const root = dag.cards.find((card) => card.id === dag.root_id);
    if (!root) continue;
    const key = `${candidate.project}:${root.id}`;
    const rank = candidate.status === "waiting_human" ? 3 : candidate.status === "blocked" ? 2 : 1;
    const previous = grouped.get(key);
    const activeTaskIds = new Set([...(previous?.item.active_task_ids ?? []), candidate.taskId]);
    const useCandidate = !previous || rank > previous.rank || (candidate.updatedAt ?? "") > (previous.item.updated_at ?? "");
    grouped.set(key, {
      rank: Math.max(rank, previous?.rank ?? 0),
      item: {
        project: candidate.project, root_task_id: root.id, title: root.title || `Task ${root.id}`,
        status: useCandidate ? candidate.status : previous.item.status,
        machine: useCandidate ? candidate.machine : previous.item.machine,
        agent: useCandidate ? candidate.agent : previous.item.agent,
        updated_at: useCandidate ? candidate.updatedAt : previous.item.updated_at,
        active_task_ids: [...activeTaskIds],
      },
    });
  }
  const resolved = dags.filter((item) => item.dag !== null).length;
  const graphAvailability = resolved === dags.length ? "available" : resolved ? "partial" : candidates.length ? "unavailable" : "available";
  return {
    schema_version: "oc.mobile-next-work/1", observed_at: new Date().toISOString(),
    partial: runtime.partial || graphAvailability !== "available",
    sources: {
      runtime: { availability: runtime.partial ? "partial" : "available" },
      task_graph: { availability: graphAvailability, ...(graphAvailability === "available" ? {} : { detail: "部分运行上下文未能解析为 Root Task" }) },
    },
    items: [...grouped.values()].map((entry) => entry.item).sort((left, right) => {
      const priority = { waiting_human: 3, blocked: 2, running: 1, active: 1 } as const;
      return priority[right.status] - priority[left.status] || (right.updated_at ?? "").localeCompare(left.updated_at ?? "");
    }),
  };
}
