import type {
  ResidentAutomation,
  ResidentAutomationActionRequest,
  ResidentAutomationPage,
  ResidentAutomationSummary,
  ResidentConnection,
  ResidentConnectionsPage,
  ResidentControlMode,
  ResidentFreshness,
  ResidentProvider,
  ResidentRun,
  ResidentRunOutput,
  ResidentRunPage,
  ResidentUsage,
} from "@oc/contract/resident";

type Accepted<T> = { readonly ok: true; readonly value: T } | { readonly ok: false; readonly reason: string };

function object(raw: unknown): Record<string, unknown> | null {
  return raw != null && typeof raw === "object" && !Array.isArray(raw)
    ? raw as Record<string, unknown> : null;
}

function strings(raw: unknown, limit = 100): string[] {
  return Array.isArray(raw)
    ? raw.filter((item): item is string => typeof item === "string").slice(0, limit)
    : [];
}

function text(raw: unknown, limit: number): string {
  return typeof raw === "string" ? raw.slice(0, limit) : "";
}

function nullableText(raw: unknown, limit = 2_000): string | null {
  return typeof raw === "string" ? raw.slice(0, limit) : null;
}

function finite(raw: unknown): number | undefined {
  return typeof raw === "number" && Number.isFinite(raw) ? raw : undefined;
}

function mode(raw: unknown): ResidentControlMode {
  // Unknown metadata must never manufacture start/pause authority.
  return raw === "api-managed" ? "api-managed" : "agent-reported";
}

function freshness(raw: unknown): ResidentFreshness {
  const source = object(raw);
  const state = source?.state;
  return {
    state: state === "fresh" || state === "stale" || state === "partial" ? state : "unknown",
    ...(finite(source?.ttl_seconds) !== undefined ? { ttl_seconds: finite(source?.ttl_seconds) } : {}),
    ...(finite(source?.age_seconds) !== undefined ? { age_seconds: finite(source?.age_seconds) } : {}),
  } as ResidentFreshness;
}

function usage(raw: unknown): ResidentUsage {
  const source = object(raw);
  if (!source) return {};
  const result: Record<string, string | number> = {};
  for (const key of ["model", "provider"] as const) {
    if (typeof source[key] === "string") result[key] = source[key].slice(0, 128);
  }
  for (const key of ["estimated_cost_usd", "duration_seconds", "duration_ms", "input_tokens", "output_tokens", "total_tokens", "cost_usd"] as const) {
    const value = finite(source[key]);
    if (value !== undefined) result[key] = value;
  }
  return result;
}

export function residentProvider(raw: unknown): ResidentProvider | null {
  const source = object(raw);
  const ref = text(source?.ref, 2_200);
  if (!source || !validResidentRef(ref, "resident-provider")) return null;
  const state = source.state;
  return {
    ref,
    kind: text(source.kind, 128),
    display_name: text(source.display_name, 160) || ref.slice("resident-provider://".length),
    state: state === "probing" || state === "ready" || state === "degraded" || state === "unavailable" || state === "stale" ? state : "declared",
    control_mode: mode(source.control_mode),
    offers: strings(source.offers),
    supported_actions: strings(source.supported_actions),
    observed_at: nullableText(source.observed_at, 64),
    freshness: freshness(source.freshness),
  };
}

function trigger(raw: unknown): ResidentAutomationSummary["trigger"] {
  const source = object(raw) ?? {};
  return {
    type: text(source.type, 32) || "unknown",
    ...(typeof source.expression === "string" ? { expression: text(source.expression, 120) } : {}),
    ...(typeof source.display === "string" ? { display: text(source.display, 160) } : {}),
    ...(typeof source.timezone === "string" ? { timezone: text(source.timezone, 64) } : {}),
    ...(typeof source.event_ref === "string" ? { event_ref: text(source.event_ref, 2_200) } : {}),
  };
}

function automationSummary(raw: unknown): ResidentAutomationSummary | null {
  const source = object(raw);
  const ref = text(source?.ref, 2_200);
  const providerRef = text(source?.provider_ref, 256);
  if (!source || !validResidentRef(ref, "resident-automation")
      || !validResidentRef(providerRef, "resident-provider")) return null;
  const state = source.state;
  return {
    ref,
    provider_ref: providerRef,
    name: text(source.name, 160) || ref,
    state: state === "paused" || state === "degraded" || state === "unavailable" ? state : "enabled",
    enabled: source.enabled !== false,
    trigger: trigger(source.trigger),
    instruction_available: source.instruction_available === true,
    next_run_at: nullableText(source.next_run_at, 64),
    last_run_at: nullableText(source.last_run_at, 64),
    last_status: nullableText(source.last_status, 64),
    revision: text(source.revision, 256),
    control_mode: mode(source.control_mode),
    supported_actions: strings(source.supported_actions),
    observed_at: nullableText(source.observed_at, 64),
    freshness: freshness(source.freshness),
  };
}

export function residentAutomation(raw: unknown): ResidentAutomation | null {
  const envelope = object(raw);
  const source = object(envelope?.automation ?? raw);
  const summary = automationSummary(source);
  if (!source || !summary) return null;
  const outputPolicy = object(source.output_policy) ?? {};
  const overrides = object(source.runtime_overrides) ?? {};
  return {
    ...summary,
    instruction: text(source.instruction, 32_000),
    instruction_kind: source.instruction_kind === "script" ? "script" : "agent",
    context_refs: strings(source.context_refs),
    output_policy: Object.fromEntries(Object.entries(outputPolicy).filter(([key, value]) =>
      ["mode", "target", "format"].includes(key) && ["string", "number", "boolean"].includes(typeof value))),
    runtime_overrides: {
      ...(typeof overrides.model === "string" ? { model: text(overrides.model, 64) } : {}),
      ...(typeof overrides.provider === "string" ? { provider: text(overrides.provider, 64) } : {}),
      ...(Array.isArray(overrides.skills) ? { skills: strings(overrides.skills, 32) } : {}),
    },
    last_error: nullableText(source.last_error),
  };
}

function residentRun(raw: unknown): ResidentRun | null {
  const source = object(raw);
  const ref = text(source?.ref, 2_200);
  const automationRef = text(source?.automation_ref, 2_200);
  const providerRef = text(source?.provider_ref, 256);
  if (!source || !validResidentRef(ref, "resident-run")
      || !validResidentRef(automationRef, "resident-automation")
      || !validResidentRef(providerRef, "resident-provider")) return null;
  const state = source.state;
  const outputs = Array.isArray(source.outputs) ? source.outputs.flatMap((rawOutput) => {
    const output = object(rawOutput);
    return output && typeof output.ref === "string"
      ? [{ ref: text(output.ref, 256), kind: text(output.kind, 64) }] : [];
  }).slice(0, 32) : [];
  return {
    ref,
    automation_ref: automationRef,
    provider_ref: providerRef,
    state: state === "queued" || state === "running" || state === "succeeded" || state === "failed" || state === "cancelled" ? state : "unknown",
    observed_at: typeof source.observed_at === "string" || typeof source.observed_at === "number" ? source.observed_at : null,
    summary: text(source.summary, 2_000),
    ...(finite(source.size) !== undefined ? { size: finite(source.size) } : {}),
    usage: usage(source.usage),
    output_available: source.output_available === true,
    outputs,
    supported_actions: strings(source.supported_actions),
    freshness: freshness(source.freshness),
  } as ResidentRun;
}

function residentConnection(raw: unknown): ResidentConnection | null {
  const source = object(raw);
  const ref = text(source?.ref, 2_200);
  const providerRef = text(source?.provider_ref, 256);
  if (!source || !validResidentRef(ref, "resident-connection")
      || !validResidentRef(providerRef, "resident-provider")) return null;
  const state = source.state;
  const direction = source.direction;
  return {
    ref,
    provider_ref: providerRef,
    name: text(source.name, 160) || ref,
    kind: text(source.kind, 64) || "connector",
    direction: direction === "inbound" || direction === "outbound" ? direction : "internal",
    state: state === "authorization-required" || state === "connected" || state === "degraded" || state === "unavailable" || state === "disabled" || state === "stale" ? state : "declared",
    description: text(source.description, 1_000),
    implementation: text(source.implementation, 128),
    evidence: text(source.evidence, 1_000),
    detail_code: text(source.detail_code, 128),
    observed_at: nullableText(source.observed_at, 64),
    control_mode: mode(source.control_mode),
    supported_actions: strings(source.supported_actions),
    freshness: freshness(source.freshness),
  };
}

export function residentAutomationPage(providersRaw: unknown, automationsRaw: unknown): ResidentAutomationPage {
  const providersEnvelope = object(providersRaw) ?? {};
  const automationsEnvelope = object(automationsRaw) ?? {};
  const providers = Array.isArray(providersEnvelope.providers)
    ? providersEnvelope.providers.flatMap((item) => residentProvider(item) ?? []) : [];
  const automations = Array.isArray(automationsEnvelope.automations)
    ? automationsEnvelope.automations.flatMap((item) => automationSummary(item) ?? []) : [];
  return {
    schema: "oc.resident-automation-page/1",
    observed_at: text(automationsEnvelope.observed_at ?? providersEnvelope.observed_at, 64),
    providers,
    automations,
    partial: providersEnvelope.partial === true || automationsEnvelope.partial === true,
    sources: [providersEnvelope, automationsEnvelope].flatMap((value) =>
      Array.isArray(value.sources) ? value.sources.filter((item): item is Record<string, unknown> => object(item) !== null) : []),
  };
}

export function residentRunPage(raw: unknown, automationRef: string): ResidentRunPage {
  const source = object(raw) ?? {};
  const runs = Array.isArray(source.runs)
    ? source.runs.flatMap((item) => residentRun(item) ?? []) : [];
  const offset = finite(source.offset) ?? 0;
  const total = finite(source.total) ?? runs.length;
  return {
    schema: "oc.resident-runs/1",
    automation_ref: automationRef,
    runs,
    total,
    next_cursor: offset + runs.length < total ? String(offset + runs.length) : null,
  };
}

export function residentRunOutput(raw: unknown): ResidentRunOutput | null {
  const source = object(raw);
  const ref = text(source?.run_ref, 2_200);
  if (!source || source.ok === false || !validResidentRef(ref, "resident-run")) return null;
  return {
    run_ref: ref,
    content: text(source.content, 1_048_576),
    truncated: source.truncated === true,
    usage: usage(source.usage),
  };
}

export function residentConnectionsPage(providersRaw: unknown, connectionsRaw: unknown): ResidentConnectionsPage {
  const providersEnvelope = object(providersRaw) ?? {};
  const connectionsEnvelope = object(connectionsRaw) ?? {};
  const providers = Array.isArray(providersEnvelope.providers)
    ? providersEnvelope.providers.flatMap((item) => residentProvider(item) ?? []) : [];
  const connections = Array.isArray(connectionsEnvelope.connections)
    ? connectionsEnvelope.connections.flatMap((item) => residentConnection(item) ?? []) : [];
  return {
    schema: "oc.resident-connections-page/1",
    observed_at: text(connectionsEnvelope.observed_at ?? providersEnvelope.observed_at, 64),
    providers,
    connections,
    partial: providersEnvelope.partial === true || connectionsEnvelope.partial === true,
    sources: [providersEnvelope, connectionsEnvelope].flatMap((value) =>
      Array.isArray(value.sources) ? value.sources.filter((item): item is Record<string, unknown> => object(item) !== null) : []),
  };
}

function canonicalComponent(raw: string): boolean {
  try { return encodeURIComponent(decodeURIComponent(raw)) === raw; } catch { return false; }
}

export function validResidentRef(raw: string, scheme: "resident-provider" | "resident-automation" | "resident-run" | "resident-connection"): boolean {
  if (!raw.startsWith(`${scheme}://`) || raw.length > 2_200 || /[\x00-\x20]/.test(raw)) return false;
  const parts = raw.slice(scheme.length + 3).split("/");
  const wanted = scheme === "resident-provider" ? 1 : scheme === "resident-run" ? 3 : 2;
  return parts.length === wanted && /^[a-z0-9][a-z0-9-]{0,63}$/.test(parts[0] ?? "")
    && parts.slice(1).every((part) => part.length > 0 && canonicalComponent(part));
}

function requiredText(raw: unknown, field: string, limit: number): Accepted<string> {
  if (typeof raw !== "string" || !raw.trim() || raw.length > limit) {
    return { ok: false, reason: `${field} must contain 1-${limit} characters` };
  }
  return { ok: true, value: raw.trim() };
}

function optionalText(raw: unknown, field: string, limit: number, allowEmpty = false): Accepted<string | undefined> {
  if (raw == null || (raw === "" && !allowEmpty)) return { ok: true, value: undefined };
  if (typeof raw !== "string" || raw.length > limit) return { ok: false, reason: `${field} is invalid` };
  return { ok: true, value: raw };
}

const ACTION_KEYS: Record<string, ReadonlySet<string>> = {
  create: new Set(["action", "provider_ref", "name", "instruction", "schedule", "output_mode", "model"]),
  update: new Set(["action", "automation_ref", "expected_revision", "name", "instruction", "schedule", "output_mode", "model"]),
  pause: new Set(["action", "automation_ref", "expected_revision", "reason"]),
  resume: new Set(["action", "automation_ref", "expected_revision"]),
  delete: new Set(["action", "automation_ref", "expected_revision"]),
  start: new Set(["action", "automation_ref", "reason"]),
};

export function acceptResidentAutomationAction(raw: unknown): Accepted<ResidentAutomationActionRequest> {
  const source = object(raw);
  const rawAction = String(source?.action ?? "");
  const action = rawAction as ResidentAutomationActionRequest["action"];
  const keys = ACTION_KEYS[action];
  if (!source || !keys) return { ok: false, reason: "action is not supported" };
  const unknown = Object.keys(source).filter((key) => !keys.has(key));
  if (unknown.length) return { ok: false, reason: `unknown fields: ${unknown.join(",")}` };
  if (action === "create" || action === "update") {
    const name = requiredText(source.name, "name", 160);
    const instruction = requiredText(source.instruction, "instruction", 32_000);
    const schedule = requiredText(source.schedule, "schedule", 120);
    const outputMode = requiredText(source.output_mode, "output_mode", 64);
    const model = optionalText(source.model, "model", 64, true);
    if (!name.ok) return name;
    if (!instruction.ok) return instruction;
    if (!schedule.ok) return schedule;
    if (!outputMode.ok) return outputMode;
    if (!model.ok) return model;
    if (action === "create") {
      const providerRef = String(source.provider_ref ?? "");
      if (!validResidentRef(providerRef, "resident-provider")) return { ok: false, reason: "provider_ref is invalid" };
      return { ok: true, value: { action, provider_ref: providerRef, name: name.value, instruction: instruction.value, schedule: schedule.value, output_mode: outputMode.value, ...(model.value !== undefined ? { model: model.value } : {}) } };
    }
    const automationRef = String(source.automation_ref ?? "");
    const revision = requiredText(source.expected_revision, "expected_revision", 256);
    if (!validResidentRef(automationRef, "resident-automation")) return { ok: false, reason: "automation_ref is invalid" };
    if (!revision.ok) return revision;
    return { ok: true, value: { action, automation_ref: automationRef, expected_revision: revision.value, name: name.value, instruction: instruction.value, schedule: schedule.value, output_mode: outputMode.value, ...(model.value !== undefined ? { model: model.value } : {}) } };
  }
  const automationRef = String(source.automation_ref ?? "");
  if (!validResidentRef(automationRef, "resident-automation")) return { ok: false, reason: "automation_ref is invalid" };
  const reason = optionalText(source.reason, "reason", 2_000);
  if (!reason.ok) return reason;
  if (action === "start") return { ok: true, value: { action, automation_ref: automationRef, ...(reason.value ? { reason: reason.value } : {}) } };
  const revision = requiredText(source.expected_revision, "expected_revision", 256);
  if (!revision.ok) return revision;
  if (action === "pause") return { ok: true, value: { action, automation_ref: automationRef, expected_revision: revision.value, ...(reason.value ? { reason: reason.value } : {}) } };
  return { ok: true, value: { action, automation_ref: automationRef, expected_revision: revision.value } };
}

export function residentActionCall(request: ResidentAutomationActionRequest, idempotencyKey: string): { readonly path: string; readonly body: Record<string, unknown>; readonly targetRef: string } {
  if (request.action === "create") return {
    path: "/v1/resident/automations", targetRef: "resident-automation://new",
    body: { name: request.name, instruction: request.instruction,
      trigger: { type: "schedule", expression: request.schedule }, context_refs: [],
      output_policy: { mode: request.output_mode }, provider_ref: request.provider_ref,
      idempotency_key: idempotencyKey,
      ...(request.model !== undefined ? { runtime_overrides: { model: request.model } } : {}) },
  };
  if (request.action === "update") return {
    path: "/v1/resident/automation/update", targetRef: request.automation_ref,
    body: { automation_ref: request.automation_ref, expected_revision: request.expected_revision,
      idempotency_key: idempotencyKey, patch: { name: request.name,
        instruction: request.instruction, trigger: { type: "schedule", expression: request.schedule },
        output_policy: { mode: request.output_mode },
        ...(request.model !== undefined ? { runtime_overrides: { model: request.model } } : {}) } },
  };
  const path = request.action === "start" ? "/v1/resident/automation-run/start"
    : `/v1/resident/automation/${request.action}`;
  return { path, targetRef: request.automation_ref,
    body: { automation_ref: request.automation_ref, idempotency_key: idempotencyKey,
      ...(request.action !== "start" ? { expected_revision: request.expected_revision } : {}),
      ...("reason" in request && request.reason ? { reason: request.reason } : {}) } };
}
