/**
 * Project Work and Project Content views, ported from the Panel routes
 * `/api/tasks/*`, `/api/projects/:p/{tasks,resources,documents,knowledge}*`,
 * `/api/task-session-bindings/*`, `/api/attempts/*`, `/api/project-intent/read`.
 *
 * Local checks are the same syntax/bounds checks Panel performed (fail fast
 * with the same error code); OC App remains the authorization authority and
 * its rejections pass through unchanged.
 */
import type { ProjectTask, ProjectTaskPage, TaskBoardColumnPage, TaskDagPage, TaskRecordPage } from "@oc/contract/task";
import { boundedText, MAX_ON_DEMAND_BODY_BYTES, MAX_RESOURCE_WRITE_BYTES, projectResourceReadRequest, resourcePath } from "./authority";
import { acceptTaskMutation, normalizeTask, projectTaskPage, taskBoardColumn, taskDag, taskMutationTarget, taskRecordPage } from "./project-tasks";
import { rejected, type OcReader } from "./reader";

const PROJECT = /^[A-Za-z0-9._~-]{1,128}$/;
const TASK = /^[0-9]+$/;
const SLUG = /^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$/;

function requireProject(project: string): string {
  if (!PROJECT.test(project)) throw rejected(404, "not_found");
  return encodeURIComponent(project);
}

function requireTask(taskId: string): string {
  if (!TASK.test(taskId)) throw rejected(404, "not_found");
  return taskId;
}

/** A 404 from a GET means "not found" to the caller, as Panel answered. */
async function found<T>(value: Promise<unknown>): Promise<T> {
  const result = await value;
  if (result == null) throw rejected(404, "not_found");
  return result as T;
}

function hasTraversal(path: string): boolean {
  return path.length > 2048 || path.split("/").some((part) => part === "..");
}

// ---- Task board / records / DAG -------------------------------------------

export async function taskBoardColumnPage(reader: OcReader, input: {
  readonly status: string; readonly project?: string; readonly q?: string; readonly cursor?: string; readonly limit?: number;
}, signal?: AbortSignal): Promise<TaskBoardColumnPage> {
  const project = input.project ?? "";
  const query = input.q ?? "";
  const cursor = input.cursor ?? "";
  const limit = input.limit ?? 20;
  if (!new Set(["todo", "ready", "running", "blocked", "done"]).has(input.status)
      || project && !PROJECT.test(project)
      || query.length > 200 || cursor.length > 512
      || !Number.isInteger(limit) || limit < 1 || limit > 50) {
    throw rejected(400, "invalid_task_board_query");
  }
  const params = new URLSearchParams({ status: input.status, limit: String(limit), level: "root" });
  if (project) params.set("project", project);
  if (query) params.set("query", query);
  if (cursor) params.set("cursor", cursor);
  return taskBoardColumn(await reader.get(`/v1/work/board?${params.toString()}`, signal));
}

export async function taskRecords(reader: OcReader, input: {
  readonly project: string; readonly q?: string; readonly cursor?: string; readonly limit?: number;
}, signal?: AbortSignal): Promise<TaskRecordPage> {
  const query = input.q ?? "";
  const cursor = input.cursor ?? "";
  const limit = input.limit ?? 30;
  if (!PROJECT.test(input.project) || query.length > 200
      || cursor.length > 512 || !Number.isInteger(limit) || limit < 1 || limit > 50) {
    throw rejected(400, "invalid_task_records_query");
  }
  const params = new URLSearchParams({ project: input.project, limit: String(limit) });
  if (query) params.set("query", query);
  if (cursor) params.set("cursor", cursor);
  return taskRecordPage(input.project, await reader.get(`/v1/work/records?${params.toString()}`, signal));
}

export function readTaskDag(reader: OcReader, project: string, taskId: string, signal?: AbortSignal): Promise<TaskDagPage> {
  if (!PROJECT.test(project) || !TASK.test(taskId)) throw rejected(400, "invalid_task_dag_query");
  return reader.get(`/v1/work/dag?project=${encodeURIComponent(project)}&task_id=${taskId}&limit=100`, signal)
    .then((value) => taskDag(project, value));
}

// ---- Project tasks ---------------------------------------------------------

export async function projectTasks(reader: OcReader, project: string, signal?: AbortSignal): Promise<ProjectTaskPage> {
  const encoded = requireProject(project);
  return projectTaskPage(project, await reader.get(`/v1/work/tasks?project=${encoded}&limit=100`, signal));
}

export async function mutateProjectTask(reader: OcReader, project: string, body: unknown): Promise<unknown> {
  requireProject(project);
  const checked = acceptTaskMutation(body);
  if (!checked.ok) throw rejected(400, "invalid_task_mutation", checked.reason);
  const target = taskMutationTarget(project, checked.value);
  return reader.post(target.path, target.body);
}

export async function projectTask(reader: OcReader, project: string, taskId: string, signal?: AbortSignal): Promise<ProjectTask> {
  const value = await found(reader.get(
    `/v1/work/task?project=${requireProject(project)}&task_id=${requireTask(taskId)}`, signal));
  const task = normalizeTask(value);
  if (!task) throw rejected(502, "invalid_task_authority_response");
  return task;
}

export function taskExecution<T>(reader: OcReader, project: string, taskId: string, signal?: AbortSignal): Promise<T> {
  return found<T>(reader.get(
    `/v1/work/task-execution?project=${requireProject(project)}&task_id=${requireTask(taskId)}&limit=100`, signal));
}

export function taskContext<T>(reader: OcReader, project: string, taskId: string, signal?: AbortSignal): Promise<T> {
  return found<T>(reader.get(
    `/v1/work/context?project=${requireProject(project)}&task_id=${requireTask(taskId)}&limit=262144`, signal));
}

export function taskSessionCandidates<T>(reader: OcReader, project: string, taskId: string, signal?: AbortSignal): Promise<T> {
  return found<T>(reader.get(
    `/v1/hands/task-session-candidates?project=${requireProject(project)}&task_id=${requireTask(taskId)}&limit=100`, signal));
}

const REQUEST_ID = /^[A-Za-z0-9][A-Za-z0-9._~-]{7,127}$/;

export function startTaskSession(reader: OcReader, project: string, taskId: string, row: Record<string, unknown>): Promise<unknown> {
  requireProject(project); requireTask(taskId);
  const requestId = String(row.request_id ?? "");
  if (!REQUEST_ID.test(requestId)) throw rejected(400, "invalid_session_request", "request_id is required");
  const allowed = new Set(["request_id", "provider_agent_ref", "dispatch_initial", "initial_message", "model_override", "reasoning_effort"]);
  if (Object.keys(row).some((key) => !allowed.has(key))) throw rejected(400, "invalid_session_request", "unknown field");
  return reader.post("/v1/hands/task-sessions/start", {
    project, task_id: taskId, idempotency_key: requestId,
    provider_agent_ref: String(row.provider_agent_ref ?? ""),
    dispatch_initial: row.dispatch_initial === true,
    ...(typeof row.initial_message === "string" ? { initial_message: row.initial_message } : {}),
    ...(typeof row.model_override === "string" ? { model_override: row.model_override } : {}),
    ...(typeof row.reasoning_effort === "string" ? { reasoning_effort: row.reasoning_effort } : {}),
  });
}

export function attachTaskSession(reader: OcReader, project: string, taskId: string, row: Record<string, unknown>): Promise<unknown> {
  requireProject(project); requireTask(taskId);
  const requestId = String(row.request_id ?? "");
  if (!REQUEST_ID.test(requestId)) throw rejected(400, "invalid_session_request", "request_id is required");
  if (Object.keys(row).some((key) => key !== "request_id" && key !== "provider_session_ref")) {
    throw rejected(400, "invalid_session_request", "unknown field");
  }
  return reader.post("/v1/hands/task-sessions/attach", {
    project, task_id: taskId, idempotency_key: requestId,
    provider_session_ref: String(row.provider_session_ref ?? ""),
  });
}

const BINDING = /^tsb_[a-f0-9]{32}$/;

export function changeTaskSessionBinding(reader: OcReader, bindingId: string, action: "release" | "activate", expectedRevision?: number): Promise<unknown> {
  if (!BINDING.test(bindingId)) throw rejected(404, "not_found");
  return reader.post(action === "activate" ? "/v1/hands/task-sessions/activate" : "/v1/hands/task-sessions/release", {
    binding_id: bindingId,
    ...(typeof expectedRevision === "number" ? { expected_revision: expectedRevision } : {}),
  });
}

const ATTEMPT = /^pat_[a-f0-9]{32}$/;

export function controlAttempt(reader: OcReader, attemptId: string, action: "takeover" | "return", expectedRevision: number): Promise<unknown> {
  if (!ATTEMPT.test(attemptId)) throw rejected(404, "not_found");
  if (!Number.isInteger(expectedRevision)) throw rejected(400, "invalid_attempt_control", "expected_revision is required");
  return reader.post(action === "takeover" ? "/v1/work/attempts/takeover" : "/v1/work/attempts/return",
    { attempt_id: attemptId, expected_revision: expectedRevision });
}

// ---- Project resources -----------------------------------------------------

export function listProjectResources<T>(reader: OcReader, project: string, path: string, signal?: AbortSignal): Promise<T> {
  requireProject(project);
  if (hasTraversal(path)) throw rejected(400, "invalid_project_resource_path");
  return found<T>(reader.get(
    `/v1/project-resources/list?subject_ref=${encodeURIComponent(`project://${project}`)}&path=${encodeURIComponent(path)}&limit=200`, signal));
}

export function readProjectResource<T>(reader: OcReader, project: string, ref: string, signal?: AbortSignal): Promise<T> {
  requireProject(project);
  const checked = projectResourceReadRequest(new URL(`https://oc.invalid/?ref=${encodeURIComponent(ref)}`), project);
  if ("error" in checked) throw rejected(400, "invalid_project_resource_ref");
  return found<T>(reader.get(
    `/v1/project-resources/read?subject_ref=${encodeURIComponent(`project://${project}`)}&ref=${encodeURIComponent(checked.ref)}&byte_budget=262144`, signal));
}

export function searchProjectResources<T>(reader: OcReader, project: string, rawQuery: string, signal?: AbortSignal): Promise<T> {
  requireProject(project);
  const query = rawQuery.trim();
  // eslint-disable-next-line no-control-regex
  if (!query || query.length > 2000 || /[\u0000-\u001f]/.test(query)) throw rejected(400, "invalid_project_resource_search");
  return found<T>(reader.get(
    `/v1/project-resources/search?query=${encodeURIComponent(query)}&project=${encodeURIComponent(project)}&limit=50`, signal));
}

const BASE64 = /^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/;

function base64Bytes(content: string): number {
  const padding = content.endsWith("==") ? 2 : content.endsWith("=") ? 1 : 0;
  return content.length / 4 * 3 - padding;
}

export type ProjectResourceOperation = "write" | "upload" | "append" | "mkdir" | "move" | "trash" | "restore" | "ingest-adr";

/** `POST /api/projects/:p/resources/:operation`, with Panel's input checks. */
export function mutateProjectResource(reader: OcReader, project: string, operation: ProjectResourceOperation, row: Record<string, unknown>): Promise<unknown> {
  requireProject(project);
  const subjectRef = `project://${project}`;
  if (operation === "ingest-adr") {
    if (typeof row.markdown !== "string" || !row.markdown || row.markdown.length > 1_048_576
        || Object.keys(row).some((key) => key !== "markdown")) {
      throw rejected(400, "invalid_project_resource_adr");
    }
    return reader.post("/v1/project-resources/ingest-adr", { project, markdown: row.markdown });
  }
  if (operation === "upload") {
    const ref = String(row.ref ?? "");
    const content = row.content;
    const encoding = row.encoding ?? "base64";
    if (!ref.startsWith(`${subjectRef}/context/resources/`)
        || typeof content !== "string" || encoding !== "base64"
        || !BASE64.test(content)
        || base64Bytes(content) > MAX_RESOURCE_WRITE_BYTES
        || Object.keys(row).some((key) => !["ref", "content", "encoding", "expected_etag"].includes(key))) {
      throw rejected(400, "invalid_project_resource_upload");
    }
    return reader.post("/v1/project-resources/upload", {
      subject_ref: subjectRef, ref, content, encoding,
      ...(typeof row.expected_etag === "string" ? { expected_etag: row.expected_etag } : {}),
    });
  }
  if (operation === "mkdir") {
    const relative = resourcePath(row.path);
    if (!relative || !relative.startsWith("resources/")) throw rejected(400, "invalid_project_resource_path");
    return reader.post("/v1/project-resources/mkdir", { subject_ref: subjectRef, path: relative });
  }
  if (operation === "move") {
    const source = resourcePath(row.source);
    const target = resourcePath(row.target);
    if (!source || !target || !source.startsWith("resources/")
        || !target.startsWith("resources/") || typeof row.expected_etag !== "string"
        || !row.expected_etag) {
      throw rejected(400, "invalid_project_resource_move");
    }
    return reader.post("/v1/project-resources/move",
      { subject_ref: subjectRef, source, target, expected_etag: row.expected_etag });
  }
  if (operation === "trash") {
    const relative = resourcePath(row.path);
    if (!relative || !relative.startsWith("resources/")
        || typeof row.expected_etag !== "string" || !row.expected_etag) {
      throw rejected(400, "invalid_project_resource_trash");
    }
    return reader.post("/v1/project-resources/trash",
      { subject_ref: subjectRef, path: relative, expected_etag: row.expected_etag });
  }
  if (operation === "restore") {
    if (row.collection !== "resources" || typeof row.trash_id !== "string"
        || !/^[0-9a-f]{32}$/.test(row.trash_id)) {
      throw rejected(400, "invalid_project_resource_restore");
    }
    return reader.post("/v1/project-resources/restore",
      { subject_ref: subjectRef, collection: "resources", trash_id: row.trash_id });
  }
  const targetName = operation === "write" ? "ref" : "destination";
  const target = String(row[targetName] ?? "");
  const text = String(row.body ?? "");
  if (!target || target.length > 4096 || text.length > 1_048_576
      || (operation === "write" && !target.startsWith(`${subjectRef}/context/`))) {
    throw rejected(400, "invalid_project_resource_write");
  }
  return reader.post(`/v1/project-resources/${operation}`, {
    subject_ref: subjectRef, [targetName]: target, body: text,
    ...(typeof row.title === "string" ? { title: row.title } : {}),
    ...(typeof row.expected_etag === "string" ? { expected_etag: row.expected_etag } : {}),
  });
}

// ---- Project documents -----------------------------------------------------

const GENRES = new Set(["product", "design", "adr", "research", "runbook", "reference"]);

export function projectDocumentPolicy<T>(reader: OcReader, project: string, signal?: AbortSignal): Promise<T> {
  return found<T>(reader.get(`/v1/project-documents/policy?slug=${requireProject(project)}`, signal));
}

export function updateProjectDocumentPolicy<T>(reader: OcReader, project: string, policy: unknown, expectedRevision: number): Promise<T> {
  requireProject(project);
  if (!Number.isInteger(expectedRevision) || policy == null || typeof policy !== "object" || Array.isArray(policy)) {
    throw rejected(400, "invalid_project_document_policy");
  }
  return reader.post("/v1/project-documents/policy", {
    slug: project, expected_revision: expectedRevision, document_policy: policy,
  }) as Promise<T>;
}

export function projectDocumentTarget<T>(reader: OcReader, project: string, genre: string, path: string, signal?: AbortSignal): Promise<T> {
  const encoded = requireProject(project);
  if (!GENRES.has(genre) || hasTraversal(path)) throw rejected(400, "invalid_project_document_target");
  return found<T>(reader.get(
    `/v1/project-documents/target?slug=${encoded}&genre=${encodeURIComponent(genre)}&path=${encodeURIComponent(path)}`, signal));
}

export function listProjectDocuments<T>(reader: OcReader, project: string, path: string, signal?: AbortSignal): Promise<T> {
  requireProject(project);
  if (hasTraversal(path)) throw rejected(400, "invalid_project_document_path");
  return found<T>(reader.get(
    `/v1/project-context/list?subject_ref=${encodeURIComponent(`project://${project}`)}&path=${encodeURIComponent(path)}&limit=200`, signal));
}

export function readProjectDocument<T>(reader: OcReader, project: string, ref: string, signal?: AbortSignal): Promise<T> {
  requireProject(project);
  if (!ref.startsWith(`project://${project}/context/`) || ref.length > 4096) throw rejected(400, "invalid_project_document_ref");
  return found<T>(reader.get(
    `/v1/project-context/read?subject_ref=${encodeURIComponent(`project://${project}`)}&ref=${encodeURIComponent(ref)}&byte_budget=262144`, signal));
}

// ---- Project knowledge promotions -----------------------------------------

const PROMOTION = /^kpr_[a-f0-9]{32}$/;

export function knowledgePromotions<T>(reader: OcReader, project: string, input: {
  readonly limit?: number; readonly state?: string; readonly task_id?: string; readonly cursor?: string;
}, signal?: AbortSignal): Promise<T> {
  requireProject(project);
  const params = new URLSearchParams({ project, limit: String(input.limit ?? 50) });
  for (const name of ["state", "task_id", "cursor"] as const) {
    const value = input[name]; if (value) params.set(name, value);
  }
  return found<T>(reader.get(`/v1/project-knowledge/promotions?${params.toString()}`, signal));
}

export function knowledgePromotion<T>(reader: OcReader, project: string, promotionId: string, signal?: AbortSignal): Promise<T> {
  requireProject(project);
  if (!PROMOTION.test(promotionId)) throw rejected(404, "not_found");
  return found<T>(reader.get(`/v1/project-knowledge/promotion?promotion_id=${promotionId}&include_draft=true`, signal));
}

export function decideKnowledgePromotion<T>(reader: OcReader, project: string, promotionId: string, row: {
  readonly decision: string; readonly expected_revision: number; readonly note?: string;
}): Promise<T> {
  requireProject(project);
  if (!PROMOTION.test(promotionId)) throw rejected(404, "not_found");
  if (!Number.isInteger(row.expected_revision)) throw rejected(400, "invalid_knowledge_promotion", "expected_revision is required");
  return reader.post("/v1/project-knowledge/decision", {
    promotion_id: promotionId, decision: row.decision,
    expected_revision: row.expected_revision, note: row.note ?? "",
  }) as Promise<T>;
}

// ---- Project Intent node bodies -------------------------------------------

/** `/api/project-intent/read`: one node body, bounded to the requested byte budget. */
export async function readProjectIntentNode(reader: OcReader, rawRef: string, byteBudget = 65536, signal?: AbortSignal): Promise<{
  readonly ref: string; readonly content: string; readonly bytes: number; readonly size: number; readonly truncated: boolean;
}> {
  const ref = rawRef.trim();
  if (!Number.isInteger(byteBudget) || byteBudget < 1 || byteBudget > MAX_ON_DEMAND_BODY_BYTES) {
    throw rejected(400, "invalid_byte_budget");
  }
  const match = /^project-intent:\/\/([^/?#]+)\/([ICADE]-[A-F0-9]{12})$/.exec(ref);
  if (!match || !SLUG.test(match[1]!)) throw rejected(404, "not_found");
  let node: Record<string, unknown> | null;
  try {
    node = await reader.get(`/v1/project-intent/read?node_ref=${encodeURIComponent(ref)}`, signal) as Record<string, unknown> | null;
  } catch {
    // Panel collapsed every upstream rejection to "not found" (no existence oracle).
    throw rejected(404, "not_found");
  }
  // A node with no body is legitimate (title-only): empty text is a real answer.
  return { ref, ...boundedText(String(node?.body ?? ""), byteBudget) };
}
