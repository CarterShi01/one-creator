/** Pure presentation rules for Agent Session records and their output pointers. */
import type { AgentSession, AgentSessionOutput, AgentSessionStatus } from "@oc/contract/agent-records";

export interface SessionCounts {
  readonly discovered: number;
  readonly pending: number;
  readonly archived: number;
  readonly not_archived: number;
}

export function sessionCounts(sessions: readonly AgentSession[]): SessionCounts {
  const counts: Record<AgentSessionStatus, number> = { discovered: 0, pending: 0, archived: 0, not_archived: 0 };
  for (const session of sessions) counts[session.status] += 1;
  return counts;
}

export function sessionOutputDestination(output: AgentSessionOutput): { readonly href: string; readonly label: string } | null {
  const ref = output.ref?.trim() ?? "";
  if (!ref) return null;
  if (output.kind === "page") {
    const match = /^project:\/\/([A-Za-z0-9._~-]{1,128})\/context\/resources\/(.+)$/.exec(ref);
    if (!match) return null;
    const slug = match[1]!, relative = match[2]!;
    const parent = relative.includes("/") ? relative.slice(0, relative.lastIndexOf("/")) : "";
    return { href: `/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${slug}`, ...(parent ? { path: parent } : {}), doc: ref }).toString()}`, label: "打开项目资料" };
  }
  if (output.kind === "task") {
    const match = /^(?:work:\/\/task\/|T-)?([0-9]+)$/.exec(ref);
    return match ? { href: `/cockpit?${new URLSearchParams({ v: "work", work_view: "dag", task: match[1]!, sel: match[1]! }).toString()}`, label: "打开工作" } : null;
  }
  if (output.kind === "team_draft") {
    return { href: "/cockpit?v=team", label: "打开团队" };
  }
  return null;
}

export const sessionStatusTone: Readonly<Record<AgentSessionStatus, "attention" | "ok" | "idle">> = {
  discovered: "attention", pending: "attention", archived: "ok", not_archived: "idle",
};
