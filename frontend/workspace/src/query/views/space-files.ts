/**
 * The space folder (ADR 0157): `GET /v1/space/{tree,file,history,history/version}`,
 * `POST /v1/space/{restore,import/preview,import/commit}`. Every path is
 * space-relative (`projects/demo/notes/a.md`, `team/...`, `work/42/context/...`);
 * the root is "". Local checks reject malformed paths before any request; OC App
 * remains the authorization authority and its refusals pass through unchanged.
 *
 * `projects/**` is edited through the `/v1/project-resources/*` write chain,
 * which takes the space path as it is; there is no space write endpoint.
 */
import { rejected, record, type OcReader } from "./reader";

export type SpaceArea = "projects" | "team" | "work" | "agents" | "meta";
export type SpaceEntryKind = "dir" | "file";

export interface SpaceEntry {
  readonly name: string;
  readonly path: string;
  readonly kind: SpaceEntryKind;
  readonly size: number | null;
  readonly modified_at: string | null;
  readonly editable: boolean;
  readonly area: SpaceArea;
}

export interface SpaceTree {
  readonly path: string;
  /** Absolute folder on the server's disk; null when the server is remote. */
  readonly local_path: string | null;
  readonly entries: readonly SpaceEntry[];
}

export interface SpaceFile {
  readonly path: string;
  readonly area: SpaceArea;
  readonly editable: boolean;
  readonly media_type: string;
  /** Bare SHA-256 hex, the same form `/v1/project-resources/write` expects as `expected_etag`. */
  readonly etag: string | null;
  readonly size: number;
  /** The body was cut to the read budget; a truncated text is never offered for editing. */
  readonly truncated: boolean;
  readonly text?: string;
  readonly content_base64?: string;
}

export interface SpaceHistoryEntry {
  readonly id: string;
  readonly source: "files" | "team";
  readonly at: string;
  readonly actor: string;
  readonly op: string;
  readonly path: string;
  readonly size: number | null;
  readonly before: string | null;
  readonly after: string | null;
  readonly revision?: string | number;
  /** Team rows: the commit reason (an approved draft's title). */
  readonly reason?: string | null;
  /** Team rows of an approved draft: the member it changed. */
  readonly profile?: string;
  readonly draft_id?: string;
}

export interface SpaceHistoryPage {
  readonly entries: readonly SpaceHistoryEntry[];
  readonly next_cursor: string | null;
}

export interface SpaceVersion {
  readonly id: string;
  readonly path: string;
  readonly size: number;
  readonly text?: string;
  readonly content_base64?: string;
}

export interface SpaceRestoreReceipt { readonly path: string; readonly restored_from: string; }

export interface SpaceRefusal {
  readonly path: string;
  readonly reason: string;
  readonly committed?: boolean;
  readonly code?: string;
}

export interface SpaceMetadataPreview {
  readonly path: string;
  readonly before: { readonly doc_type: string | null; readonly tags: readonly string[]; readonly curated: boolean };
  readonly after: { readonly doc_type: string | null; readonly tags: readonly string[]; readonly curated: boolean };
}

export interface SpaceImportPreview {
  readonly import_id: string;
  readonly projects: {
    readonly create: readonly string[];
    readonly update: number;
    readonly unchanged: number;
    readonly directories: number;
    readonly metadata: number;
    readonly metadata_preview: readonly SpaceMetadataPreview[];
    readonly metadata_preview_truncated: boolean;
    readonly refused: readonly SpaceRefusal[];
  };
  readonly team: { readonly changes: number; readonly refused: readonly SpaceRefusal[] };
  readonly work: { readonly skipped: number };
  /** Self-descriptions in agents/: never imported (each Agent rewrites its own). */
  readonly agents: { readonly skipped: number };
  /** What the import does not do, as the server states it. */
  readonly limits: readonly string[];
}

export interface SpaceImportReceipt {
  readonly projects: { readonly created: number; readonly files_written: number };
  readonly team: { readonly revision: string | number | null };
  readonly failed: readonly SpaceRefusal[];
  /** null means the server did not supply an explicit per-item outcome. */
  readonly complete: boolean | null;
}

const AREAS = new Set<SpaceArea>(["projects", "team", "work", "agents", "meta"]);
const PROJECT = /^[A-Za-z0-9._~-]{1,128}$/;
const HISTORY_ID = /^[A-Za-z0-9._:~-]{1,256}$/;
const IMPORT_ID = /^[A-Za-z0-9._:~-]{1,256}$/;
const BASE64 = /^[A-Za-z0-9+/]*={0,2}$/;

/** A normalized space-relative path, or null when it could escape the space. */
export function spacePath(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const path = value.replace(/\/+$/, "");
  if (!path) return "";
  if (path.length > 2048 || path.startsWith("/") || path.includes("\\") || path.includes("\0")
      || /^[A-Za-z]:/.test(path)) return null;
  const parts = path.split("/");
  if (parts.some((part) => !part || part === "." || part === "..")) return null;
  return path;
}

function requirePath(value: string): string {
  const path = spacePath(value);
  if (path === null) throw rejected(400, "invalid_space_path");
  return path;
}

/** Which top-level area a path belongs to ("" is the root, reported as "meta"). */
export function spaceArea(path: string): SpaceArea {
  const head = path.split("/")[0] ?? "";
  if (head === "projects" || head === "team" || head === "work" || head === "agents") return head;
  return "meta";
}

/** The parent of a space path ("" for top-level entries and the root). */
export function spaceParent(path: string): string {
  return path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
}

/** The Project a space path belongs to (`projects/<slug>/<rest>`), or null. */
export function spaceProject(path: string): string | null {
  const checked = spacePath(path);
  if (!checked) return null;
  const [area, project, ...rest] = checked.split("/");
  return area === "projects" && project && PROJECT.test(project) && rest.length ? project : null;
}

/** Editing follows the Project owner's flag, never a document-category allowlist. */
export function spaceFileEditable(path: string, editable: boolean): boolean {
  return editable && spaceProject(path) !== null;
}

// ---- Normalizers -------------------------------------------------------------

function text(value: unknown, fallback = ""): string {
  return typeof value === "string" ? value : fallback;
}

function nullableText(value: unknown): string | null {
  return typeof value === "string" && value ? value : null;
}

function nullableNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : null;
}

function area(value: unknown, path: string): SpaceArea {
  return typeof value === "string" && AREAS.has(value as SpaceArea) ? value as SpaceArea : spaceArea(path);
}

function refusals(value: unknown): SpaceRefusal[] {
  return Array.isArray(value) ? value.map(record).map((row) => ({
    path: text(row.path), reason: text(row.reason, "未说明原因"),
    ...(row.committed === true ? { committed: true } : {}),
    ...(typeof row.code === "string" ? { code: row.code } : {}),
  })) : [];
}

function revision(value: unknown): string | number | null {
  return nullableText(value) ?? nullableNumber(value);
}

function metadataState(value: unknown): SpaceMetadataPreview["before"] {
  const row = record(value);
  if ((row.doc_type !== null && typeof row.doc_type !== "string")
      || !Array.isArray(row.tags) || !row.tags.every((tag) => typeof tag === "string")
      || typeof row.curated !== "boolean") throw rejected(502, "invalid_space_metadata_preview");
  return { doc_type: row.doc_type, tags: row.tags, curated: row.curated };
}

function metadataPreview(value: unknown): SpaceMetadataPreview[] {
  if (value === undefined) return [];
  if (!Array.isArray(value)) throw rejected(502, "invalid_space_metadata_preview");
  return value.map((item) => {
    const row = record(item);
    const path = spacePath(row.path);
    if (!path || !spaceProject(path)) throw rejected(502, "invalid_space_metadata_preview");
    return { path, before: metadataState(row.before), after: metadataState(row.after) };
  });
}

export function normalizeSpaceEntry(value: unknown): SpaceEntry | null {
  const row = record(value);
  const path = spacePath(row.path);
  if (!path) return null;
  const kind = row.kind === "dir" || row.kind === "file" ? row.kind : null;
  if (!kind) return null;
  return {
    name: text(row.name) || path.split("/").at(-1)!,
    path, kind,
    size: nullableNumber(row.size),
    modified_at: nullableText(row.modified_at),
    editable: row.editable === true,
    area: area(row.area, path),
  };
}

export function normalizeSpaceTree(value: unknown, requested: string): SpaceTree {
  const row = record(value);
  const entries = Array.isArray(row.entries)
    ? row.entries.flatMap((item) => { const entry = normalizeSpaceEntry(item); return entry ? [entry] : []; })
    : [];
  return {
    path: spacePath(row.path) ?? requested,
    local_path: nullableText(row.local_path),
    entries: [...entries].sort((left, right) => (left.kind === right.kind ? 0 : left.kind === "dir" ? -1 : 1)
      || left.name.localeCompare(right.name)),
  };
}

export function normalizeSpaceFile(value: unknown, requested: string): SpaceFile {
  const row = record(value);
  const path = spacePath(row.path) ?? requested;
  return {
    path,
    area: area(row.area, path),
    editable: row.editable === true,
    media_type: text(row.media_type, "application/octet-stream"),
    etag: nullableText(row.etag),
    size: nullableNumber(row.size) ?? 0,
    truncated: row.truncated === true,
    ...(typeof row.text === "string" ? { text: row.text } : {}),
    ...(typeof row.content_base64 === "string" ? { content_base64: row.content_base64 } : {}),
  };
}

export function normalizeSpaceHistory(value: unknown): SpaceHistoryPage {
  const row = record(value);
  const entries = Array.isArray(row.entries) ? row.entries.flatMap((item): SpaceHistoryEntry[] => {
    const entry = record(item);
    const id = text(entry.id);
    if (!id) return [];
    return [{
      id,
      source: entry.source === "team" ? "team" : "files",
      at: text(entry.at),
      actor: text(entry.actor, "unknown"),
      op: text(entry.op, "write"),
      path: text(entry.path),
      size: nullableNumber(entry.size),
      before: nullableText(entry.before),
      after: nullableText(entry.after),
      ...(revision(entry.revision) !== null ? { revision: revision(entry.revision)! } : {}),
    }];
  }) : [];
  return { entries, next_cursor: nullableText(row.next_cursor) };
}

export function normalizeSpaceVersion(value: unknown, id: string): SpaceVersion {
  const row = record(value);
  return {
    id: text(row.id, id),
    path: text(row.path),
    size: nullableNumber(row.size) ?? 0,
    ...(typeof row.text === "string" ? { text: row.text } : {}),
    ...(typeof row.content_base64 === "string" ? { content_base64: row.content_base64 } : {}),
  };
}

export function normalizeImportPreview(value: unknown): SpaceImportPreview {
  const row = record(value);
  const projects = record(row.projects);
  const team = record(row.team);
  const work = record(row.work);
  const importId = text(row.import_id);
  if (!importId) throw rejected(502, "invalid_space_import_preview");
  return {
    import_id: importId,
    projects: {
      create: Array.isArray(projects.create) ? projects.create.map(String) : [],
      update: nullableNumber(projects.update) ?? 0,
      unchanged: nullableNumber(projects.unchanged) ?? 0,
      directories: nullableNumber(projects.directories) ?? 0,
      metadata: nullableNumber(projects.metadata) ?? 0,
      metadata_preview: metadataPreview(projects.metadata_preview),
      metadata_preview_truncated: projects.metadata_preview_truncated === true,
      refused: refusals(projects.refused),
    },
    team: { changes: nullableNumber(team.changes) ?? 0, refused: refusals(team.refused) },
    work: { skipped: nullableNumber(work.skipped) ?? 0 },
    agents: { skipped: nullableNumber(record(row.agents).skipped) ?? 0 },
    limits: Array.isArray(row.limits) ? row.limits.filter((item): item is string => typeof item === "string") : [],
  };
}

export function normalizeImportReceipt(value: unknown): SpaceImportReceipt {
  const row = record(value);
  const projects = record(row.projects);
  const team = record(row.team);
  const failed = refusals(row.failed);
  return {
    projects: { created: nullableNumber(projects.created) ?? 0, files_written: nullableNumber(projects.files_written) ?? 0 },
    team: { revision: revision(team.revision) },
    failed,
    complete: Array.isArray(row.failed) ? row.complete !== false && failed.length === 0 : null,
  };
}

// ---- Requests ----------------------------------------------------------------

async function found(value: Promise<unknown>): Promise<unknown> {
  const result = await value;
  if (result == null) throw rejected(404, "not_found");
  return result;
}

export async function readSpaceTree(reader: OcReader, path: string, signal?: AbortSignal): Promise<SpaceTree> {
  const checked = requirePath(path);
  return normalizeSpaceTree(await found(reader.get(`/v1/space/tree?path=${encodeURIComponent(checked)}`, signal)), checked);
}

export async function readSpaceFile(reader: OcReader, path: string, signal?: AbortSignal): Promise<SpaceFile> {
  const checked = requirePath(path);
  if (!checked) throw rejected(400, "invalid_space_path");
  return normalizeSpaceFile(await found(reader.get(`/v1/space/file?path=${encodeURIComponent(checked)}`, signal)), checked);
}

export async function readSpaceHistory(reader: OcReader, input: {
  readonly path: string; readonly limit?: number; readonly cursor?: string;
}, signal?: AbortSignal): Promise<SpaceHistoryPage> {
  const path = requirePath(input.path);
  const limit = input.limit ?? 50;
  const cursor = input.cursor ?? "";
  if (!Number.isInteger(limit) || limit < 1 || limit > 200 || cursor.length > 512) throw rejected(400, "invalid_space_history_query");
  const params = new URLSearchParams({ path, limit: String(limit) });
  if (cursor) params.set("cursor", cursor);
  return normalizeSpaceHistory(await found(reader.get(`/v1/space/history?${params.toString()}`, signal)));
}

export async function readSpaceVersion(reader: OcReader, id: string, signal?: AbortSignal): Promise<SpaceVersion> {
  if (!HISTORY_ID.test(id)) throw rejected(404, "not_found");
  return normalizeSpaceVersion(await found(reader.get(`/v1/space/history/version?id=${encodeURIComponent(id)}`, signal)), id);
}

export async function restoreSpaceVersion(reader: OcReader, id: string): Promise<SpaceRestoreReceipt> {
  if (!HISTORY_ID.test(id)) throw rejected(400, "invalid_space_history_id");
  const row = record(await reader.post("/v1/space/restore", { id }));
  return { path: text(row.path), restored_from: text(row.restored_from, id) };
}

export function spaceExportPath(includeHistory: boolean): string {
  return `/v1/space/export?history=${includeHistory ? "1" : "0"}`;
}

export async function previewSpaceImport(reader: OcReader, archiveBase64: string): Promise<SpaceImportPreview> {
  if (!archiveBase64 || archiveBase64.length % 4 !== 0 || !BASE64.test(archiveBase64)) throw rejected(400, "invalid_space_archive");
  return normalizeImportPreview(await reader.post("/v1/space/import/preview", { archive_base64: archiveBase64 }));
}

export async function commitSpaceImport(reader: OcReader, importId: string): Promise<SpaceImportReceipt> {
  if (!IMPORT_ID.test(importId)) throw rejected(400, "invalid_space_import_id");
  return normalizeImportReceipt(await reader.post("/v1/space/import/commit", { import_id: importId }));
}

/** Standard base64 of raw bytes, in chunks so large archives do not overflow the call stack. */
export function bytesToBase64(bytes: Uint8Array): string {
  let binary = "";
  for (let index = 0; index < bytes.length; index += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(index, index + 0x8000));
  }
  return btoa(binary);
}

/** Join a server-local folder with a space path, keeping the folder's separator style. */
export function localSpacePath(localRoot: string, path: string): string {
  const separator = localRoot.includes("\\") && !localRoot.includes("/") ? "\\" : "/";
  const root = localRoot.replace(/[\\/]+$/, "");
  return path ? `${root}${separator}${path.split("/").join(separator)}` : root || localRoot;
}

/** Human size: "512 B", "3.4 KB", "1.2 MB". */
export function sizeLabel(size: number | null | undefined): string {
  if (size == null) return "—";
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}
