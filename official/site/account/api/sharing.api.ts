import type {
  ShareFolder, ShareMailbox, SharePackage, SharePackageFile, SharePackagePreview, ShareRecord, SharingStatus,
} from "../../../identity/contract/sharing";
import { shareViewPath } from "../../../identity/contract/share-links";

export class SharingApiError extends Error {
  constructor(readonly status: number, readonly code: string) {
    super(code);
  }
}

function object(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function invalid(): never {
  throw new SharingApiError(502, "invalid_sharing_response");
}

function item(value: unknown): ShareRecord {
  if (!object(value) || typeof value.id !== "string" || !/^share_[A-Za-z0-9_-]{24}$/.test(value.id)
      || ["sender_account_id", "source_instance_id", "subject", "body", "package_digest",
        "draft_id", "intent_id"].some((key) => typeof value[key] !== "string")
      || typeof value.package_digest !== "string" || !/^[a-f0-9]{64}$/.test(value.package_digest)
      || typeof value.subject !== "string" || [...value.subject].length > 160
      || typeof value.body !== "string" || new TextEncoder().encode(value.body).length > 64 * 1024
      || !Array.isArray(value.recipients) || value.recipients.length < 1 || value.recipients.length > 10
      || value.recipients.some((id) => typeof id !== "string" || !id)
      || new Set(value.recipients).size !== value.recipients.length
      || !Number.isSafeInteger(value.package_size) || Number(value.package_size) < 0
      || Number(value.package_size) > 8 * 1024 * 1024
      || !Number.isSafeInteger(value.draft_revision) || Number(value.draft_revision) < 1
      || typeof value.created_at !== "string" || !Number.isFinite(Date.parse(value.created_at))
      || typeof value.expires_at !== "string" || !Number.isFinite(Date.parse(value.expires_at))
      || (value.revoked_at !== null && (typeof value.revoked_at !== "string"
        || !Number.isFinite(Date.parse(value.revoked_at))))) return invalid();
  if (value.share_url !== undefined && value.share_url !== `${window.location.origin}${shareViewPath(value.id)}`) return invalid();
  return value as unknown as ShareRecord;
}

function packagePreview(value: unknown): SharePackagePreview {
  if (!object(value) || !["project", "team"].includes(String(value.kind))
      || !object(value.source)
      || typeof value.created_at !== "string" || !Array.isArray(value.files) || value.files.length > 2000
      || !Array.isArray(value.dependencies) || value.dependencies.length > 256) return invalid();
  const files: SharePackageFile[] = value.files.map((file: unknown) => {
    if (!object(file) || typeof file.path !== "string" || !file.path || file.path.length > 1024
        || !Number.isSafeInteger(file.size) || Number(file.size) < 0 || Number(file.size) > 8 * 1024 * 1024
        || typeof file.sha256 !== "string" || !/^[a-f0-9]{64}$/.test(file.sha256)
        || typeof file.media_type !== "string" || file.media_type.length > 200) return invalid();
    return { path: file.path, size: Number(file.size), sha256: file.sha256, media_type: file.media_type };
  });
  const dependencies = value.dependencies.map((dependency: unknown) => {
    if (!object(dependency) || typeof dependency.ref !== "string"
        || dependency.version !== null && typeof dependency.version !== "string"
        || typeof dependency.required !== "boolean") return invalid();
    return { ref: dependency.ref, version: dependency.version, required: dependency.required };
  });
  let file: SharePackagePreview["file"] = null;
  if (value.file !== null) {
    const selected = value.file;
    if (!object(selected) || typeof selected.path !== "string" || !files.some((entry) => entry.path === selected.path)
        || selected.state !== "text" && selected.state !== "binary" && selected.state !== "too_large"
        || selected.state === "text" && (typeof selected.text !== "string" || new TextEncoder().encode(selected.text).length > 64 * 1024)
        || selected.state !== "text" && selected.text !== null) return invalid();
    file = {
      path: selected.path, state: selected.state,
      text: typeof selected.text === "string" ? selected.text : null,
    };
  }
  const source = value.source;
  if (typeof source.ref !== "string" || typeof source.title !== "string" || typeof source.revision !== "string"
      || value.kind !== "project" && value.kind !== "team") return invalid();
  return {
    kind: value.kind, source: { ref: source.ref, title: source.title, revision: source.revision },
    created_at: value.created_at, files, dependencies, file,
  };
}

async function request(path: string, signal?: AbortSignal, mutation?: object): Promise<Record<string, unknown>> {
  const controller = new AbortController();
  const abort = () => controller.abort();
  signal?.addEventListener("abort", abort, { once: true });
  if (signal?.aborted) controller.abort();
  const timer = setTimeout(abort, 30_000);
  try {
    const response = await fetch(path, {
      credentials: "same-origin", cache: "no-store", signal: controller.signal,
      headers: { accept: "application/json", ...(mutation ? { "content-type": "application/json" } : {}) },
      ...(mutation ? { method: "POST", body: JSON.stringify(mutation) } : {}),
    });
    let body: unknown;
    try { body = await response.json(); } catch { throw new SharingApiError(response.status, "invalid_sharing_response"); }
    if (!object(body)) return invalid();
    if (!response.ok) throw new SharingApiError(response.status,
      typeof body.error === "string" ? body.error : "sharing_request_failed");
    return body;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", abort);
  }
}

export const sharingApi = {
  async status(accountId: string, signal?: AbortSignal): Promise<SharingStatus> {
    const body = await request("/api/sharing/status", signal);
    if (body.enabled !== true || !object(body.account) || typeof body.account.id !== "string"
        || typeof body.account.email !== "string" || typeof body.account.display_name !== "string"
        || !object(body.limits)
        || (body.instance_id !== null && typeof body.instance_id !== "string")) return invalid();
    if (body.account.id !== accountId) throw new SharingApiError(401, "sharing_account_changed");
    return body as unknown as SharingStatus;
  },
  async mailbox(folder: ShareFolder, cursor: string | null, signal?: AbortSignal): Promise<ShareMailbox> {
    const query = new URLSearchParams({ folder, limit: "20" });
    if (cursor !== null) query.set("cursor", cursor);
    const body = await request(`/api/sharing/mailbox?${query}`, signal);
    if (body.schema !== "oc.share-mailbox/1" || body.folder !== folder || !Array.isArray(body.items)
        || (body.next_cursor !== null && typeof body.next_cursor !== "string")) return invalid();
    return {
      schema: "oc.share-mailbox/1", folder, items: body.items.map(item),
      next_cursor: body.next_cursor as string | null,
    };
  },
  async item(id: string, signal?: AbortSignal): Promise<{ item: ShareRecord }> {
    return { item: item((await request(`/api/sharing/item?share_id=${encodeURIComponent(id)}`, signal)).item) };
  },
  async preview(accountId: string, id: string, path: string | null, signal?: AbortSignal): Promise<{ item: ShareRecord; preview: SharePackagePreview }> {
    const query = new URLSearchParams({ share_id: id, ...(path !== null ? { path } : {}) });
    const body = await request(`/api/sharing/preview?${query}`, signal);
    if (body.account_id !== accountId) throw new SharingApiError(401, "sharing_account_changed");
    const record = item(body.item);
    if (record.id !== id) return invalid();
    return { item: record, preview: packagePreview(body.preview) };
  },
  async revoke(id: string): Promise<{ item: ShareRecord }> {
    return { item: item((await request("/api/sharing/revoke", undefined, { share_id: id })).item) };
  },
  async package(record: ShareRecord): Promise<Blob> {
    const body = await request(`/api/sharing/package?share_id=${encodeURIComponent(record.id)}`);
    if (typeof body.package_base64 !== "string" || body.package_base64.length > Math.ceil(8 * 1024 * 1024 / 3) * 4
        || body.digest !== record.package_digest || body.size !== record.package_size) return invalid();
    const pack = body as unknown as SharePackage;
    let binary: string;
    try { binary = atob(pack.package_base64); } catch { return invalid(); }
    if (binary.length !== pack.size || btoa(binary) !== pack.package_base64) return invalid();
    const bytes = new Uint8Array(binary.length);
    for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
    const digest = [...new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))]
      .map((byte) => byte.toString(16).padStart(2, "0")).join("");
    if (digest !== pack.digest) return invalid();
    return new Blob([bytes], { type: "application/octet-stream" });
  },
};
