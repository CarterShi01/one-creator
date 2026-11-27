/**
 * Activity: who changed what, for one resource or one selected object
 * (design 第七节). Durable Operations are the default human reports; unlinked
 * space history remains explicitly single-change evidence, not invented goals.
 * The existing `/v1/changes` stream invalidates `space-files` queries and the open change notices
 * (`project.change`, `team.change`, `work.change`) that OC raises only for
 * writes made through an Agent connection.
 *
 * A row is a receipt when an unseen Agent change notice covers its object and
 * the row is not older than the notice. Receipts go on top; their paths get the
 * 「新」 mark in the object view.
 */
import type { HubMessage } from "@oc/contract/automation";
import type { ActionTarget } from "./agent-actions";
import type { ResourceModule } from "./resource-actions";
import type { ReviewObject } from "./resource-review";
import type { SpaceHistoryEntry } from "./space-files";
import type { ChangeOperation } from "./change-history";

export interface ActivityEntry {
  readonly key: string;
  readonly module: ResourceModule;
  readonly objects: readonly ReviewObject[];
  readonly at: string;
  /** Principal or Agent label as the server recorded it. */
  readonly actor: string;
  /** Plain Chinese: what happened. */
  readonly summary: string;
  /** Space path of the changed file, when there is one. */
  readonly path: string;
  readonly receipt: boolean;
  readonly operation?: ChangeOperation;
  readonly paths?: readonly string[];
  readonly legacy?: boolean;
}

const OPS: Readonly<Record<string, string>> = {
  write: "更新了", mkdir: "新建了目录", move: "移动了", trash: "回收了", restore: "恢复了",
  import: "导入了", external: "在 OC 外改了",
};

function leaf(path: string): string {
  return path.split("/").filter(Boolean).at(-1)?.replace(/\.md$/, "") ?? path;
}

/** Rows of `GET /v1/space/history` as Activity entries. */
export function activityFromHistory(entries: readonly SpaceHistoryEntry[]): readonly ActivityEntry[] {
  const result: ActivityEntry[] = [];
  for (const entry of entries) {
    const at = entry.at ?? "";
    const actor = entry.actor ?? "";
    if (entry.source === "team" || entry.path === "team" || entry.path.startsWith("team/")) {
      const reason = entry.reason ?? "";
      // An approved draft's row names the member it changed (R1-S6-3).
      const profile = entry.profile ?? "";
      result.push({ key: entry.id, module: "team", objects: profile ? [{ kind: "member", id: profile }] : [], at, actor,
        path: entry.path, receipt: false,
        summary: entry.op === "seed" ? "装上了内置团队"
          : profile ? `改动了成员「${profile}」${reason ? `：${reason}` : ""}`
          : reason ? `改动了团队：${reason}` : "改动了团队" });
      continue;
    }
    const parts = entry.path.split("/");
    if (parts[0] === "projects" && parts[1]) {
      const rest = parts.slice(2).join("/");
      result.push({ key: entry.id, module: "project", objects: [{ kind: "project", id: parts[1] }], at, actor,
        path: entry.path, receipt: false,
        summary: `${OPS[entry.op] ?? "改动了"}「${rest ? leaf(rest) : parts[1]}」` });
    } else if (parts[0] === "work" && parts[1]) {
      result.push({ key: entry.id, module: "work", objects: [{ kind: "task", id: parts[1] }], at, actor,
        path: entry.path, receipt: false,
        summary: `${OPS[entry.op] ?? "改动了"}「${leaf(parts.slice(2).join("/") || parts[1])}」` });
    }
  }
  return result.map((entry) => ({ ...entry, legacy: true }));
}

/** One report per intent on a resource page, even after many tool calls. */
export function activityFromOperations(operations: readonly ChangeOperation[]): readonly ActivityEntry[] {
  return operations.flatMap((operation) => {
    const groups = new Map<ResourceModule, ReviewObject[]>();
    for (const path of [...operation.scope, ...operation.paths]) {
      const [area, id] = path.split("/");
      const module: ResourceModule | null = area === "projects" ? "project" : area === "work" ? "work"
        : area === "team" ? "team" : area === "agents" ? "agent" : null;
      if (!module) continue;
      const objects = groups.get(module) ?? [];
      const kind = module === "project" ? "project" : module === "work" ? "task" : module === "agent" ? "agent" : null;
      if (kind && id && !objects.some((object) => object.kind === kind && object.id === id)) objects.push({ kind, id });
      if (module === "team" && id === "members") {
        const member = path.split("/")[2];
        if (member && !objects.some((object) => object.kind === "member" && object.id === member)) {
          objects.push({ kind: "member", id: member });
        }
      }
      groups.set(module, objects);
    }
    return [...groups].map(([module, objects]) => ({
      key: `operation:${operation.id}:${module}`, module, objects,
      at: operation.updatedAt, actor: operation.actor, summary: operation.intent,
      path: operation.paths[0] ?? "", paths: operation.paths, receipt: false, operation,
    }));
  });
}

export function activityFromChangeHistory(operations: readonly ChangeOperation[],
                                          history: readonly SpaceHistoryEntry[]): readonly ActivityEntry[] {
  const linked = new Set(operations.flatMap((operation) => [...operation.historyIds, ...(operation.ownerHistoryIds ?? [])]));
  return [...activityFromOperations(operations), ...activityFromHistory(history.filter((entry) => !linked.has(entry.id)))];
}

/**
 * Adapter for the Agent resource. S3 adds `agent.change` notices (subject
 * `agent://<id>`, raised when an Agent files a session or updates its
 * self-description); each one becomes a receipt row here. S6 must make sure the
 * list it passes in contains them (the router's 「资料变更」 type may not list
 * `agent.change` as a source yet).
 */
export function activityFromAgentChanges(items: readonly HubMessage[]): readonly ActivityEntry[] {
  return items.filter((item) => item.message.message_type === "agent.change").flatMap((item) => {
    const subject = item.message.subject_refs.find((ref) => ref.startsWith("agent://")) ?? "";
    const id = subject.slice("agent://".length);
    return id ? [{
      key: item.message.ref, module: "agent" as const, objects: [{ kind: "agent" as const, id }],
      at: item.message.occurred_at, actor: "", summary: item.message.summary, path: "", receipt: false,
    }] : [];
  });
}

/** An unseen Agent change on one object, from the open change notices. */
export interface ChangeNotice {
  readonly module: ResourceModule;
  readonly object: ReviewObject | null;
  readonly since: string;
  readonly operationId?: string;
}

/** `oc-app://team` is the one subject of the whole Team area. */
export function changeNotices(items: readonly HubMessage[]): readonly ChangeNotice[] {
  const result: ChangeNotice[] = [];
  for (const item of items) {
    if (!item.unseen && item.effective_disposition !== "unread") continue;
    const type = item.message.message_type;
    const subject = item.message.subject_refs[0] ?? "";
    const since = item.message.occurred_at;
    const operationRef = item.message.subject_refs.find((ref) => ref.startsWith("oc-app://change-operation/"));
    if (operationRef && ["project.change", "team.change", "work.change", "agent.change"].includes(type)) {
      const operationId = operationRef.slice("oc-app://change-operation/".length);
      // The exact id, rather than a bounded notice's subject list, covers a
      // report on every resource page without marking another intent.
      for (const module of ["project", "work", "team", "agent"] as const) {
        result.push({ module, object: null, since, operationId });
      }
      continue;
    }
    if (type === "project.change" && subject.startsWith("project://")) {
      result.push({ module: "project", object: { kind: "project", id: subject.slice("project://".length) }, since });
    } else if (type === "work.change" && subject.startsWith("work://task/")) {
      result.push({ module: "work", object: { kind: "task", id: subject.slice("work://task/".length) }, since });
    } else if (type === "agent.change" && subject.startsWith("agent://")) {
      result.push({ module: "agent", object: { kind: "agent", id: subject.slice("agent://".length) }, since });
    } else if (type === "team.change") {
      // One dot for the whole Team area: a later change to another member must still
      // count, so the notice covers every Team row (the rows themselves name the member).
      result.push({ module: "team", object: null, since });
    }
  }
  return result;
}

/** Mark the rows an unseen Agent change notice covers. */
export function markReceipts(entries: readonly ActivityEntry[], notices: readonly ChangeNotice[]): readonly ActivityEntry[] {
  return entries.map((entry) => ({
    ...entry,
    receipt: notices.some((notice) => notice.module === entry.module && entry.at >= notice.since
      && (!notice.operationId || entry.operation?.id === notice.operationId)
      && (notice.object === null || entry.objects.some((object) => object.kind === notice.object!.kind && object.id === notice.object!.id))),
  }));
}

/**
 * Rows for one page: the resource, or one selected object. Receipts first,
 * then newest first.
 */
export function filterActivity(entries: readonly ActivityEntry[], module: ResourceModule,
                               target?: Pick<ActionTarget, "kind" | "id">): readonly ActivityEntry[] {
  return entries.filter((entry) => entry.module === module
    && (!target || entry.objects.some((object) => object.kind === target.kind && object.id === target.id)))
    .slice().sort((a, b) => Number(b.receipt) - Number(a.receipt) || b.at.localeCompare(a.at));
}

/** Paths the object view marks 「新」. */
export function freshPaths(entries: readonly ActivityEntry[]): ReadonlySet<string> {
  return new Set(entries.filter((entry) => entry.receipt).flatMap((entry) => entry.paths ?? (entry.path ? [entry.path] : [])));
}

/** The space history path for a page: the whole resource, or one object. */
export function activityPath(module: ResourceModule, target?: Pick<ActionTarget, "kind" | "id">): string | null {
  if (module === "project") return target?.kind === "project" ? `projects/${target.id}` : "projects";
  if (module === "work") return target?.kind === "task" ? `work/${target.id}` : "work";
  if (module === "team") return "team";
  return null;
}

/** 「你」 for the person's own writes; otherwise the recorded name. */
export function actorLabel(actor: string, self: string): string {
  const bare = actor.replace(/^principal:\/\//, "");
  return !bare ? "OC" : bare === self.replace(/^principal:\/\//, "") ? "你" : bare;
}

/** 刚刚 / 今天 09:40 / 昨天 / 3 天前 / 2026-11-02, in the viewer's local time. */
export function whenLabel(at: string, now: Date = new Date()): string {
  const instant = Date.parse(at);
  if (Number.isNaN(instant)) return at || "—";
  const moment = new Date(instant);
  if (now.getTime() - instant < 60_000 && now.getTime() >= instant) return "刚刚";
  const day = (value: Date) => new Date(value.getFullYear(), value.getMonth(), value.getDate()).getTime();
  const days = Math.round((day(now) - day(moment)) / 86_400_000);
  if (days === 0) return `今天 ${String(moment.getHours()).padStart(2, "0")}:${String(moment.getMinutes()).padStart(2, "0")}`;
  if (days === 1) return "昨天";
  if (days > 1 && days < 7) return `${days} 天前`;
  return `${moment.getFullYear()}-${String(moment.getMonth() + 1).padStart(2, "0")}-${String(moment.getDate()).padStart(2, "0")}`;
}
