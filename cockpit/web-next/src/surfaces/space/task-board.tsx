import { useInfiniteQuery } from "@tanstack/react-query";
import type { TaskStatus } from "@oc/contract/task";
import { queryKeys, spaceApi } from "@/query";

export type BoardStatus = Exclude<TaskStatus, "archived">;
export const BOARD_STATUSES = ["todo", "ready", "running", "blocked", "done"] as const;

function useColumn(status: BoardStatus, project: string, query: string) {
  return useInfiniteQuery({
    queryKey: queryKeys.space.taskColumn(status, project, query),
    initialPageParam: "",
    queryFn: ({ pageParam, signal }) =>
      spaceApi.taskColumn(status, project, query, pageParam, signal),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    staleTime: 10_000,
  });
}

export function useTaskBoard(project: string, query: string) {
  const todo = useColumn("todo", project, query);
  const ready = useColumn("ready", project, query);
  const running = useColumn("running", project, query);
  const blocked = useColumn("blocked", project, query);
  const done = useColumn("done", project, query);
  return [
    { status: "todo", query: todo },
    { status: "ready", query: ready },
    { status: "running", query: running },
    { status: "blocked", query: blocked },
    { status: "done", query: done },
  ] as const;
}
