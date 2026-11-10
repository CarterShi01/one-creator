import type { Message } from "@oc/contract/message";
import { taskDetailHref, taskFromRef } from "@/query/views/dispatch";

const DISPATCH_PRODUCER = "work.dispatch";
const LINKED_TYPES = new Set([
  "work.lease.waiting", "work.lease.blocked", "work.lease.completed",
  "work.dispatch.unclaimed", "work.dispatch.available",
]);

/**
 * Navigation only: a dispatch Message names its Task with a `kanban://` subject
 * ref; the link opens that Task's detail, where its question can be answered.
 */
export function messageTaskLink(message: Message): { readonly href: string; readonly label: string } | null {
  if (message.producer_id !== DISPATCH_PRODUCER || !LINKED_TYPES.has(message.message_type)) return null;
  const tasks = [...new Set(message.subject_refs.filter((ref) => ref.startsWith("kanban://")))];
  if (tasks.length !== 1) return null;
  const task = taskFromRef(tasks[0]);
  if (!task) return null;
  const waiting = message.message_type === "work.lease.waiting" && message.state === "open";
  return { href: taskDetailHref(task.project, task.taskId), label: waiting ? "去回答问题" : "查看 Task" };
}
