import type {
  CronActionRequest,
  CronJobDetail,
  CronRunDetail,
  CronRunPage,
  CronRunSummary,
  CronRunUsage,
  CronUpdatableFields,
} from "../../contract/cron.js";
import type { AuthorityReadSet } from "../../contract/authority-read.js";
import { CRON_STATE, type CronJobProjection } from "../../contract/board.js";

export function buildCronJobs(reads: AuthorityReadSet): CronJobProjection[] | null {
  if (reads.cron == null) return null;
  return reads.cron.map((job) => ({
    ...job,
    state: (CRON_STATE as readonly string[]).includes(String(job.state)) ? job.state : "unknown",
    skills: Array.isArray(job.skills) ? job.skills.slice(0, 32) : [],
  }));
}

/**
 * The on-demand read plus write-action boundary for scheduled jobs,
 * mirroring the same treatment used for the board.
 *
 * The same discipline as the board: a closed set rejecting unknown keys,
 * never passing a raw body through for the private side to interpret;
 * visibility gated by a 404, requiring the target to already be in this
 * principal's scoped Automation query, with nonexistent and invisible returning
 * the identical 404 so a non-founder gets no existence oracle; and a
 * second constructive allowlist on the private side, making this shape
 * validation depth, never the sole boundary.
 *
 * Scheduled jobs are entirely invisible to a non-founder (the sanitizer
 * always returns null for them), so the visibility check is naturally
 * always false for a non-founder already — no second, separate
 * non-founder rule is needed, and none should be added.
 */

function object(raw: unknown): Record<string, unknown> | null {
  return raw != null && typeof raw === "object" && !Array.isArray(raw)
    ? raw as Record<string, unknown>
    : null;
}

function nullableText(raw: unknown): string | null {
  return typeof raw === "string" ? raw : null;
}

// matches the private side's own job-id pattern exactly — the same rule
// enforced on both boundaries is the established practice in this repo
const JOB_ID = /^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,63}$/;
const RUN_FILENAME = /^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}\.md$/;

export function isCronJobId(raw: string): boolean {
  return JOB_ID.test(raw) && raw !== "." && raw !== "..";
}

export function isCronRunFilename(raw: string): boolean {
  return RUN_FILENAME.test(raw) && !raw.includes("..");
}

// on-demand read: a constructive allowlist, nothing exists unless explicitly picked

function toUsage(raw: unknown): CronRunUsage {
  const source = object(raw);
  if (!source) return {};
  const usage: CronRunUsage = {};
  const text = (key: "model" | "provider") => {
    if (typeof source[key] === "string") usage[key] = source[key] as string;
  };
  const num = (key: "estimated_cost_usd" | "duration_seconds"
    | "input_tokens" | "output_tokens" | "total_tokens") => {
    const value = source[key];
    // only finite values are accepted. When unavailable, the key is
    // omitted entirely, never filled with 0 — a real zero cost and no cost
    // recorded this run are different things
    if (typeof value === "number" && Number.isFinite(value)) usage[key] = value;
  };
  text("model"); text("provider");
  num("estimated_cost_usd"); num("duration_seconds");
  num("input_tokens"); num("output_tokens"); num("total_tokens");
  return usage;
}

export function buildCronJobDetail(raw: unknown): CronJobDetail | null {
  const envelope = object(raw);
  if (!envelope || envelope.ok !== true) return null;
  const source = object(envelope.job);
  if (!source || source.id == null) return null;
  return {
    id: String(source.id),
    name: String(source.name ?? ""),
    schedule: String(source.schedule ?? ""),
    schedule_display: nullableText(source.schedule_display),
    enabled: source.enabled !== false,
    state: nullableText(source.state),
    next_run_at: nullableText(source.next_run_at),
    last_run_at: nullableText(source.last_run_at),
    last_status: nullableText(source.last_status),
    last_error: nullableText(source.last_error),
    profile: nullableText(source.profile),
    model: nullableText(source.model),
    provider: nullableText(source.provider),
    deliver: nullableText(source.deliver),
    skills: Array.isArray(source.skills) ? source.skills.map(String).slice(0, 32) : [],
    no_agent: source.no_agent === true,
    prompt: nullableText(source.prompt),
    script: nullableText(source.script),
    ...(typeof source.project_ref === "string" ? { project_ref: source.project_ref } : {}),
    ...(typeof source.profile_ref === "string" ? { profile_ref: source.profile_ref } : {}),
    ...(typeof source.last_session_ref === "string" ? { last_session_ref: source.last_session_ref } : {}),
  };
}

export function buildCronRuns(raw: unknown): CronRunPage | null {
  const source = object(raw);
  if (!source || source.ok !== true) return null;
  const runs = Array.isArray(source.runs) ? source.runs : [];
  const page: CronRunSummary[] = runs.flatMap((rawRun) => {
    const run = object(rawRun);
    if (run?.filename == null) return [];
    return [{
      filename: String(run.filename),
      size: typeof run.size === "number" && Number.isFinite(run.size) ? Math.max(0, Math.trunc(run.size)) : 0,
      modified: typeof run.modified === "number" && Number.isFinite(run.modified) ? run.modified : 0,
      usage: toUsage(run.usage),
    }];
  });
  return {
    job_id: String(source.job_id ?? ""),
    runs: page,
    total: typeof source.total === "number" && Number.isFinite(source.total) ? source.total : page.length,
    offset: typeof source.offset === "number" && Number.isFinite(source.offset) ? source.offset : 0,
  };
}

export function buildCronRunDetail(raw: unknown): CronRunDetail | null {
  const source = object(raw);
  if (!source || source.ok !== true || source.filename == null) return null;
  return {
    job_id: String(source.job_id ?? ""),
    filename: String(source.filename),
    content: String(source.content ?? ""),
    snippet: String(source.snippet ?? ""),
    usage: toUsage(source.usage),
  };
}

// the write-action boundary

type Accepted<T> = { ok: true; value: T } | { ok: false; reason: string };

function requiredText(raw: unknown, field: string, maxLength: number): Accepted<string> {
  if (typeof raw !== "string") return { ok: false, reason: `${field} 必须是字符串` };
  const value = raw.trim();
  return value && value.length <= maxLength
    ? { ok: true, value }
    : { ok: false, reason: `${field} 长度须为 1-${maxLength}` };
}

function optionalText(raw: unknown, field: string, maxLength: number): Accepted<string | undefined> {
  if (raw == null || raw === "") return { ok: true, value: undefined };
  return requiredText(raw, field, maxLength);
}

function acceptSkills(raw: unknown): Accepted<string[] | undefined> {
  if (raw == null) return { ok: true, value: undefined };
  if (!Array.isArray(raw)) return { ok: false, reason: "skills 必须是数组" };
  if (raw.length > 32) return { ok: false, reason: "skills 最多 32 项" };
  const values: string[] = [];
  for (const item of raw) {
    if (typeof item !== "string" || !item.trim() || item.length > 64) {
      return { ok: false, reason: "skills 每项须为 1-64 字符的字符串" };
    }
    values.push(item.trim());
  }
  return { ok: true, value: values };
}

/** The closed set of updatable fields, aligned with the private side's
 own updatable set — never accepting a field the scheduler itself owns. */
const UPDATABLE = new Set([
  "name", "prompt", "schedule", "deliver", "skills", "model", "provider", "enabled",
]);

function acceptUpdates(raw: unknown): Accepted<CronUpdatableFields> {
  const source = object(raw);
  if (!source) return { ok: false, reason: "updates 必须是对象" };
  const extra = Object.keys(source).filter((key) => !UPDATABLE.has(key));
  if (extra.length) return { ok: false, reason: `updates 含不可改字段:${extra.join(",")}` };
  const updates: CronUpdatableFields = {};

  if ("name" in source) {
    const got = optionalText(source.name, "name", 160);
    if (!got.ok) return got;
    if (got.value !== undefined) updates.name = got.value;
  }
  if ("prompt" in source) {
    const got = requiredText(source.prompt, "prompt", 32000);
    if (!got.ok) return got;
    updates.prompt = got.value;
  }
  if ("schedule" in source) {
    const got = requiredText(source.schedule, "schedule", 120);
    if (!got.ok) return got;
    updates.schedule = got.value;
  }
  if ("deliver" in source) {
    const got = optionalText(source.deliver, "deliver", 64);
    if (!got.ok) return got;
    if (got.value !== undefined) updates.deliver = got.value;
  }
  if ("skills" in source) {
    const got = acceptSkills(source.skills);
    if (!got.ok) return got;
    if (got.value !== undefined) updates.skills = got.value;
  }
  // model/provider accept an empty string, the only way to express
  // clearing an override — the private side normalizes an empty string to none
  for (const key of ["model", "provider"] as const) {
    if (!(key in source)) continue;
    if (source[key] !== "" && typeof source[key] !== "string") {
      return { ok: false, reason: `${key} 必须是字符串` };
    }
    if (String(source[key]).length > 64) return { ok: false, reason: `${key} 最长 64` };
    updates[key] = String(source[key]);
  }
  if ("enabled" in source) {
    if (typeof source.enabled !== "boolean") return { ok: false, reason: "enabled 必须是布尔" };
    updates.enabled = source.enabled;
  }
  if (!Object.keys(updates).length) return { ok: false, reason: "updates 为空" };
  return { ok: true, value: updates };
}

const ALLOWED_KEYS: Record<string, Set<string>> = {
  "cron.create": new Set(["action", "prompt", "schedule", "name", "deliver", "skills", "model", "provider"]),
  "cron.update": new Set(["action", "job_id", "updates"]),
  "cron.delete": new Set(["action", "job_id"]),
  "cron.pause": new Set(["action", "job_id", "reason"]),
  "cron.resume": new Set(["action", "job_id"]),
  "cron.run": new Set(["action", "job_id"]),
};

/** The boundary for public-side direct actions: an unknown action,
 unknown key, or invalid job id all fail before ever reaching the private side. */
export function acceptCronAction(raw: unknown): Accepted<CronActionRequest> {
  const source = object(raw);
  if (!source) return { ok: false, reason: "定时动作必须是对象" };
  const action = String(source.action ?? "");
  const keys = ALLOWED_KEYS[action];
  if (!keys) return { ok: false, reason: "action 不在定时动作闭集" };
  const extra = Object.keys(source).filter((key) => !keys.has(key));
  if (extra.length) return { ok: false, reason: `定时动作含未知字段:${extra.join(",")}` };

  if (action === "cron.create") {
    const prompt = requiredText(source.prompt, "prompt", 32000);
    if (!prompt.ok) return prompt;
    const schedule = requiredText(source.schedule, "schedule", 120);
    if (!schedule.ok) return schedule;
    const name = optionalText(source.name, "name", 160);
    if (!name.ok) return name;
    const deliver = optionalText(source.deliver, "deliver", 64);
    if (!deliver.ok) return deliver;
    const skills = acceptSkills(source.skills);
    if (!skills.ok) return skills;
    const model = optionalText(source.model, "model", 64);
    if (!model.ok) return model;
    const provider = optionalText(source.provider, "provider", 64);
    if (!provider.ok) return provider;
    return { ok: true, value: {
      action,
      prompt: prompt.value,
      schedule: schedule.value,
      ...(name.value ? { name: name.value } : {}),
      ...(deliver.value ? { deliver: deliver.value } : {}),
      ...(skills.value ? { skills: skills.value } : {}),
      ...(model.value ? { model: model.value } : {}),
      ...(provider.value ? { provider: provider.value } : {}),
    } };
  }

  const jobId = String(source.job_id ?? "");
  if (!isCronJobId(jobId)) return { ok: false, reason: "job_id 非法" };

  if (action === "cron.update") {
    const updates = acceptUpdates(source.updates);
    return updates.ok ? { ok: true, value: { action, job_id: jobId, updates: updates.value } } : updates;
  }
  if (action === "cron.pause") {
    const reason = optionalText(source.reason, "reason", 2000);
    return reason.ok
      ? { ok: true, value: { action, job_id: jobId, ...(reason.value ? { reason: reason.value } : {}) } }
      : reason;
  }
  if (action === "cron.delete") return { ok: true, value: { action, job_id: jobId } };
  if (action === "cron.resume") return { ok: true, value: { action, job_id: jobId } };
  if (action === "cron.run") return { ok: true, value: { action, job_id: jobId } };
  return { ok: false, reason: "action 不在定时动作闭集" };
}

const TOOL: Record<string, string> = {
  "cron.create": "cron_create",
  "cron.update": "cron_update",
  "cron.delete": "cron_delete",
  "cron.pause": "cron_pause",
  "cron.resume": "cron_resume",
  "cron.run": "cron_run_now",
};

export function cronActionToolCall(request: CronActionRequest): {
  tool: string;
  args: Record<string, unknown>;
} {
  const { action, ...args } = request;
  return { tool: TOOL[action], args };
}

/** The object reference a write action affects, used for the audit
 receipt — the cron scheme is already allowed in the private side's own
 reference-scheme closed set. */
export function cronActionRef(request: CronActionRequest): string {
  return request.action === "cron.create" ? "cron://new" : `cron://${request.job_id}`;
}
