import type { Message } from "@oc/contract/message";

/** Navigation only: Provider SSO and server-side Session access still authorize entry. */
export function messageExecutionHref(message: Message): string | null {
  if (message.producer_id !== "automation.prefect" || message.message_type !== "automation.hitl.waiting"
      || message.kind !== "action_required" || message.completion_policy !== "source" || message.state !== "open") return null;
  const sessions = [...new Set(message.subject_refs.filter((ref) => ref.startsWith("session://")))];
  const tasks = [...new Set(message.subject_refs.filter((ref) => ref.startsWith("kanban://")))];
  if (sessions.length !== 1 || tasks.length !== 1) return null;
  const session = /^session:\/\/omnigent\/([A-Za-z0-9][A-Za-z0-9._~-]{0,255})$/.exec(sessions[0] ?? "");
  const task = /^kanban:\/\/([A-Za-z0-9][A-Za-z0-9._~-]*)\/_work\/([1-9][0-9]*)$/.exec(tasks[0] ?? "");
  const sessionId = session?.[1], project = task?.[1], taskId = task?.[2];
  if (!sessionId || !project || !taskId) return null;
  const params = new URLSearchParams({ v: "workbench", workbench: "execution",
    session: sessionId, project, task: taskId, entry: "today" });
  return `/cockpit?${params}`;
}