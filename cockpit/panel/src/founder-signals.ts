import type { MessageGroup, MessageItem, Ref, Severity } from "../../contract/cockpit.js";
import type { SourceObservation } from "../../contract/experience.js";

type Row = Record<string, unknown>;

export interface FounderSignalProjection {
  messages: MessageItem[];
  source: SourceObservation;
}

function object(value: unknown): Row {
  if (value == null || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("FounderSignal value must be an object");
  }
  return value as Row;
}

function text(row: Row, key: string): string {
  const value = row[key];
  if (typeof value !== "string" || !value.trim()) throw new Error(`FounderSignal ${key} is missing`);
  return value;
}

function ref(value: unknown): Ref {
  const row = object(value);
  return { label: text(row, "label"), href: text(row, "href") };
}

function message(value: unknown): MessageItem {
  const row = object(value);
  const severity = text(row, "severity") as Severity;
  const group = text(row, "group") as MessageGroup;
  const mode = text(row, "mode") as NonNullable<MessageItem["mode"]>;
  if (!["critical", "high", "info", "ok"].includes(severity)) throw new Error("FounderSignal severity is invalid");
  if (!["decision", "digest", "workflow", "external", "infra", "cost"].includes(group)) throw new Error("FounderSignal group is invalid");
  if (!["action_required", "update"].includes(mode)) throw new Error("FounderSignal mode is invalid");
  const action = row.action_ref == null ? undefined : ref(row.action_ref);
  const subjects = Array.isArray(row.subject_refs)
    ? row.subject_refs.filter((item): item is string => typeof item === "string") : [];
  const project = subjects.find((item) => item.startsWith("project://"))?.slice("project://".length);
  return {
    id: text(row, "signal_id"), severity, group, mode,
    blocking: row.blocking === true,
    summary: text(row, "summary"),
    evidence_ref: ref(row.evidence_ref),
    ...(action ? { action_ref: action } : {}),
    ...(typeof row.guide === "string" && row.guide ? { guide: row.guide } : {}),
    resolution: row.resolution === "source" ? "source" : "acknowledge",
    producer_id: text(row, "producer_id"),
    signal_type: text(row, "signal_type"),
    subject_refs: subjects,
    occurred_at: text(row, "occurred_at"),
    ...(project ? { origin: { kind: "project" as const, slug: project, label: project } } : {}),
  };
}

export function founderSignals(value: unknown): FounderSignalProjection {
  const document = object(value);
  if (document.schema !== "oc.founder-signal-overview/1") {
    throw new Error("FounderSignal overview schema is unsupported");
  }
  if (!Array.isArray(document.signals)) throw new Error("FounderSignal overview has no signals");
  const messages = document.signals.map(message);
  const sourceRow = object(document.source);
  return {
    messages,
    source: {
      ok: sourceRow.ok === true,
      state: sourceRow.state === "ready" ? (messages.length ? "ok" : "empty") : "unavailable",
      fetched_at: typeof document.observed_at === "string" ? document.observed_at : null,
      ...(sourceRow.ok === true ? {} : { detail: "Founder Communication unavailable" }),
    },
  };
}

export function relatedFounderSignals(messages: readonly MessageItem[], kind: string, id: string,
                                      projectSlugs: readonly string[] = []): MessageItem[] {
  const direct = `${kind}://${id}`;
  const projects = new Set(projectSlugs.map((slug) => `project://${slug}`));
  return messages.filter((item) => item.subject_refs?.some((subject) =>
    subject === direct || projects.has(subject)) === true);
}
