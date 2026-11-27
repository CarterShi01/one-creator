import { queryOptions } from "@tanstack/react-query";
import type { ProjectTypeCatalog, TypedProject } from "@oc/contract/project-types";
import { apiClient } from "./api-client";

export const projectTypeKeys = { all: ["space", "project-types"] as const };
export const projectTypesApi = {
  catalog: (signal?: AbortSignal) => apiClient.get<ProjectTypeCatalog>("/v1/projects/types", signal),
  update: (project: Pick<TypedProject, "slug" | "revision">, types: readonly string[]) =>
    apiClient.request<unknown>("/v1/projects/update", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ slug: project.slug, expected_revision: project.revision, types }),
    }),
};
export const projectTypeQueries = {
  catalog: () => queryOptions({ queryKey: projectTypeKeys.all, queryFn: ({ signal }) => projectTypesApi.catalog(signal), staleTime: 10_000, retry: false }),
};

export function projectTypeChange(project: TypedProject, key: string, include: boolean, catalog: ProjectTypeCatalog): readonly string[] {
  if (project.status === "archived") throw new Error("归档项目只读，不能修改类型。");
  const next = [...new Set(include ? [...project.types, key] : project.types.filter((value) => value !== key))].sort();
  const resolved = new Set(catalog.entries.filter((entry) => entry.status === "resolved").map((entry) => entry.key));
  const missing = [...new Set([...project.types, ...next])].filter((type) => !resolved.has(type));
  if (missing.length) throw new Error(`必须先在团队恢复缺失类型成员：${missing.join("、")}。移除类型也不能绕过原约束。`);
  return next;
}
