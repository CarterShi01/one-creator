import { useInfiniteQuery } from "@tanstack/react-query";
import type { TaskStatus } from "@oc/contract/task";
import { queryKeys, workApi } from "@/query";

export type BoardStatus = Exclude<TaskStatus, "archived">;
export const BOARD_STATUSES = ["todo", "ready", "running", "blocked", "done"] as const;

function useColumn(status: BoardStatus, project: string, query: string, enabled: boolean) {
  return useInfiniteQuery({
    queryKey: queryKeys.work.column(status, project, query),
    initialPageParam: "",
    queryFn: ({ pageParam, signal }) =>
      workApi.column(status, project, query, pageParam, signal),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    staleTime: 10_000,
    enabled,
  });
}

/** `project`: "" for every visible Task, "none" for Tasks without a Project, or a slug. */
export function useTaskBoard(project: string, query: string, enabled = true) {
  const todo = useColumn("todo", project, query, enabled);
  const ready = useColumn("ready", project, query, enabled);
  const running = useColumn("running", project, query, enabled);
  const blocked = useColumn("blocked", project, query, enabled);
  const done = useColumn("done", project, query, enabled);
  return [
    { status: "todo", query: todo },
    { status: "ready", query: ready },
    { status: "running", query: running },
    { status: "blocked", query: blocked },
    { status: "done", query: done },
  ] as const;
}
