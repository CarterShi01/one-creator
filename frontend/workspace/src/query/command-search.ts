import { spaceApi } from "./space.api";
import { workApi } from "./work.api";
import { taskDetailHref } from "./views/dispatch";

export interface ContentDestination {
  readonly id: string;
  readonly label: string;
  readonly detail: string;
  readonly href: string;
}
export interface CommandSearchResult {
  readonly matches: readonly ContentDestination[];
  readonly unavailable: readonly string[];
}

export async function searchCommandContent(query: string, signal: AbortSignal): Promise<CommandSearchResult> {
  const text = query.trim();
  if (text.length < 2 || text.length > 200 || /[\u0000-\u001f\u007f]/u.test(text)) throw new TypeError("请输入 2 到 200 个字符。");
  const settled = await Promise.allSettled([
    spaceApi.index("", text, "", signal),
    Promise.all(["todo", "ready", "running", "blocked", "done"].map((status) => workApi.column(status, "", text, "", signal))),
    spaceApi.searchAllResources(text, signal),
  ]);
  if (signal.aborted) throw new DOMException("Search canceled", "AbortError");
  const matches = new Map<string, ContentDestination>();
  const unavailable: string[] = [];
  const [projects, tasks, resources] = settled;
  if (projects.status === "fulfilled") {
    for (const project of projects.value.projects.slice(0, 10)) matches.set(`project:${project.slug}`, {
      id: `project:${project.slug}`, label: project.title, detail: "项目",
      href: `/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${project.slug}` })}`,
    });
  } else unavailable.push("项目");
  if (tasks.status === "fulfilled") {
    for (const task of tasks.value.flatMap((page) => page.tasks).slice(0, 10)) matches.set(`task:${task.id}`, {
      id: `task:${task.id}`, label: task.title, detail: "工作",
      href: taskDetailHref(task.id, task.project),
    });
  } else unavailable.push("工作");
  const resourceShape = resources.status === "fulfilled" && Array.isArray(resources.value.hits)
    && resources.value.hits.slice(0, 20).every((hit) => hit && typeof hit === "object"
      && typeof hit.ref === "string" && typeof hit.name === "string" && typeof hit.project === "string");
  if (resources.status === "fulfilled" && resourceShape) {
    for (const resource of resources.value.hits.slice(0, 10)) {
      const task = /^work:\/\/task\/([0-9]+)(?:\/|$)/.exec(resource.ref);
      matches.set(resource.ref, {
        id: resource.ref, label: resource.name, detail: "项目资料",
        href: task ? taskDetailHref(task[1]!) : `/cockpit?${new URLSearchParams({
          v: "projects", obj: `project:${resource.project}`, ptab: "content", doc: resource.ref,
        })}`,
      });
    }
  } else unavailable.push("项目资料");
  return { matches: [...matches.values()].slice(0, 20), unavailable };
}
