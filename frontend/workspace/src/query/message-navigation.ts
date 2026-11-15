import type { Message } from "@oc/contract/message";
import { taskDetailHref, taskFromRef } from "./views/dispatch";

const DISPATCH_PRODUCER = "work.dispatch";
const LINKED_TYPES = new Set([
  "work.lease.waiting", "work.lease.blocked", "work.lease.completed",
  "work.dispatch.unclaimed", "work.dispatch.available",
]);

/**
 * Navigation only: a dispatch Message names its Task with a `work://task/{id}`
 * subject ref; the link opens that Task's detail, where its question can be answered.
 */
export function messageTaskLink(message: Message, hrefForTask = taskDetailHref): { readonly href: string; readonly label: string } | null {
  if (message.producer_id !== DISPATCH_PRODUCER || !LINKED_TYPES.has(message.message_type)) return null;
  const tasks = [...new Set(message.subject_refs.filter((ref) => ref.startsWith("work://task/")))];
  if (tasks.length !== 1) return null;
  const task = taskFromRef(tasks[0]);
  if (!task) return null;
  const waiting = message.message_type === "work.lease.waiting" && message.state === "open";
  return { href: hrefForTask(task.taskId), label: waiting ? "去回答问题" : "查看 Task" };
}

const TEAM_HREF = "/cockpit?v=team";

/**
 * Where a person goes to deal with a message: the task, project or page it is
 * about. A message is settled in the module that owns the matter, never in the
 * message list itself. Returns null when nothing in OC can be opened for it.
 */
export function messageTarget(message: Message, hrefForTask = taskDetailHref): { readonly href: string; readonly label: string } | null {
  const dispatch = messageTaskLink(message, hrefForTask);
  if (dispatch) return dispatch;
  const refs = [...message.subject_refs, ...message.evidence_refs];
  const task = refs.map((ref) => taskFromRef(ref)).find(Boolean);
  if (task) return { href: hrefForTask(task.taskId), label: "查看任务" };
  const project = refs.find((ref) => ref.startsWith("project://"))?.slice("project://".length).split("/", 1)[0];
  if (project) {
    const params = new URLSearchParams({ v: "projects", obj: `project:${project}` });
    if (message.message_type === "project.knowledge-promotion.pending") {
      params.set("ptab", "content");
      params.set("content_view", "review");
      return { href: `/cockpit?${params}`, label: "去确认" };
    }
    return { href: `/cockpit?${params}`, label: "查看项目" };
  }
  if (message.message_type.startsWith("team.")) return { href: TEAM_HREF, label: "查看团队" };
  if (message.message_type.startsWith("operations.")) return { href: "/cockpit?v=onboarding&system=health", label: "查看健康状态" };
  return null;
}

/** The address of one message in 自动化 › 消息. */
export function messageHref(messageId: string): string {
  return `/cockpit?${new URLSearchParams({ v: "automation", automation_view: "messages", f: "all", msg: messageId })}`;
}
