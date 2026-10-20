import { queryOptions } from "@tanstack/react-query";
import { notebookApi } from "./knowledge.api";
import { queryKeys } from "./keys";

export const notebookQueries = {
  page: () => queryOptions({ queryKey: queryKeys.notebook.page(), queryFn: ({ signal }) => notebookApi.page(signal), staleTime: 15_000 }),
  note: (path: string) => queryOptions({ queryKey: queryKeys.notebook.note(path), queryFn: ({ signal }) => notebookApi.note(path, signal), staleTime: 60_000 }),
};
