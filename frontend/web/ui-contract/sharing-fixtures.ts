import type { Page } from "@playwright/test";
import type { DraftFile, DraftRecord, ExpertCatalogEntry, ImportPreview, ImportResult, ShareLocalRecord, ShareRecord } from "@oc/contract/sharing";

interface FixtureImport { preview: ImportPreview; entry?: string; result?: ImportResult; publicationPending?: boolean; unconfirmed?: boolean }

export async function mockSharingApi(page: Page, { enabled = true, canSend = true, shareId = "share-remote", shareUrl = "" } = {}) {
  const files: Record<string, DraftFile> = {
    "notes/method.md": { path: "notes/method.md", size: 12, sha256: "1".repeat(64), content: "Original draft method.",
      encoding: "utf-8", truncated: false, editable: true, draft_revision: 3 },
    "resources/diagram.png": { path: "resources/diagram.png", size: 10, sha256: "2".repeat(64), content: "AA==",
      encoding: "base64", truncated: false, editable: false, draft_revision: 3 },
    "resources/oversize.txt": { path: "resources/oversize.txt", size: 1024 * 1024 + 2, sha256: "3".repeat(64), content: "Only the bounded prefix.",
      encoding: "utf-8", truncated: true, editable: false, draft_revision: 3 },
  };
  const previews = new Map<string, FixtureImport>();
  const state = {
    draft: {
      id: "draft-local", revision: 3, owner_ref: "principal://e2e", source_ref: "project://algorithm_practice",
      source_kind: "project", source_title: "算法训练", subject: "分享训练方法", body: "A private explanation.", recipients: ["oc-friend"],
      attachments: [{ name: "project.oc.zip", digest: "a".repeat(64), size: 600, file_count: 3,
        files: Object.values(files).map((file) => ({ path: file.path, size: file.size, sha256: file.sha256, media_type: file.encoding === "utf-8" ? "text/plain" : "image/png" })),
        source_ref: "project://algorithm_practice", source_revision: "1" }],
      status: "draft", created_at: "2026-11-26T01:00:00Z", updated_at: "2026-11-26T01:00:00Z",
      send_intent_id: null, share_id: null, error: null,
    } as DraftRecord,
    writes: [] as { path: string; body: Record<string, unknown> }[],
    deleted: false, files, importStatus: "imported", installed: new Set<string>(),
    sendCommittedFailure: false, importCommittedFailure: false, publicationPending: 0, centerAcceptedShare: false,
    instanceId: "local-instance", includeLocal: true, previews, reads: [] as string[],
    local: { state: "not_downloaded", instance_id: "local-instance", preview_id: null, result: null, preview_expired: false } as ShareLocalRecord,
  };
  const share: ShareRecord = {
    id: shareId, ...(shareUrl ? { share_url: shareUrl } : {}), sender_account_id: "oc-friend", source_instance_id: "remote-instance",
    recipients: ["oc-owner"], subject: "来自朋友的项目", body: "Review before importing.", package_digest: "b".repeat(64), package_size: 600,
    created_at: "2026-11-26T01:00:00Z", expires_at: "2099-12-01T00:00:00Z", revoked_at: null,
    draft_id: "remote-draft", draft_revision: 2, intent_id: "remote-intent",
  };
  const catalog: ExpertCatalogEntry[] = ["oc-project-coach", "evidence-reviewer", "context-librarian", "oc-codex-execution", "oc-claude-research"].map((id) => ({
    id, name: id === "oc-project-coach" ? "项目教练" : id, description: "A native Team method package.", scenario: "项目规划与证据核对",
    harnesses: id === "oc-codex-execution" ? ["codex"] : id === "oc-claude-research" ? ["claude-code"] : ["codex", "claude-code"],
    version: "1.0.0", license: "OC bundled", installed: false,
    package_digest: "c".repeat(64), source: "bundled-private-Team",
    ...(id === "oc-codex-execution" ? { name: "Codex 执行专家", description: "Codex 执行：先读仓库约束，再小步实现、运行定向测试并核对 diff。", scenario: "代码执行与测试验收" } : {}),
    ...(id === "oc-claude-research" ? { name: "Claude 研究专家", description: "Claude 研究：拆解研究问题、交叉检查来源、区分事实与推断并保留证据。", scenario: "研究与证据核对" } : {}),
  }));
  const withLocal = (item: ShareRecord): ShareRecord => state.includeLocal ? { ...item, local: item.id === share.id
    ? { ...state.local, instance_id: state.instanceId }
    : { state: "not_downloaded", instance_id: state.instanceId, preview_id: null, result: null, preview_expired: false } } : item;
  const presentPreview = (saved: FixtureImport): ImportPreview => {
    const result = saved.result || saved.preview.result || null;
    return { ...saved.preview, result, ...(result ? { can_commit: false, conflicts: [...saved.preview.conflicts, "local_import_applied"] }
      : saved.unconfirmed || saved.publicationPending ? { can_commit: false, conflicts: [...saved.preview.conflicts, "local_import_applying"] }
        : Date.parse(saved.preview.expires_at) <= Date.now() ? { can_commit: false, conflicts: [...saved.preview.conflicts, "local_import_preview_expired"] } : {}) };
  };
  const rememberLocal = (preview: ImportPreview, result: ImportResult | null, uncertain = false) => {
    state.local = { state: uncertain ? "unconfirmed" : result ? result.status === "partial" ? "partial" : "imported" : "downloaded",
      instance_id: state.instanceId, preview_id: preview.id, result,
      preview_expired: Date.parse(preview.expires_at) <= Date.now(), package_digest: share.package_digest };
  };
  const makePreview = (kind: "project" | "team", target: string | null, entry?: string) => {
    const preview: ImportPreview = {
      id: `preview-${previews.size + 1}`, kind, source_ref: kind === "project" ? "project://friend-project" : `team/${entry}`,
      target_slug: target, files: [{ path: kind === "project" ? "notes/shared.md" : `team/${entry}/role.yaml`,
        size: 80, sha256: "d".repeat(64), action: "create" }],
      dependencies: [{ ref: "native-directory", resolved: true }], conflicts: [], can_commit: true,
      digest: "e".repeat(64), expires_at: "2099-12-01T00:00:00Z",
    };
    if (entry && state.installed.has(entry)) return { ...preview, conflicts: ["team_member_already_exists_no_implicit_overwrite"], can_commit: false };
    return preview;
  };
  await page.route((url) => url.pathname.startsWith("/v1/account/sharing/"), async (route) => {
    const url = new URL(route.request().url()), path = url.pathname.slice("/v1/account/sharing".length);
    const method = route.request().method();
    const body = method === "GET" ? {} : route.request().postDataJSON() as Record<string, unknown>;
    if (method !== "GET") state.writes.push({ path, body });
    else state.reads.push(`${path}${url.search}`);
    const ok = (json: unknown) => route.fulfill({ json });
    const conflict = () => route.fulfill({ status: 409, json: { detail: "share_draft_revision_conflict" } });
    if (path === "/status") return ok({ enabled, can_send: enabled && canSend, reason: enabled && canSend ? null : "实例尚未安全绑定，仍可本地编辑草稿。",
      account: enabled && canSend ? { id: "oc-owner", email: "owner@example.com", display_name: "Official Owner" } : null,
      instance_id: enabled && canSend ? state.instanceId : null, limits: { package_bytes: 8 * 1024 * 1024, body_bytes: 65536, recipients: 10 } });
    if (path === "/drafts") return ok({ drafts: state.deleted ? [] : [state.draft] });
    if (path === "/draft") return ok({ draft: state.draft });
    if (path === "/draft-file") {
      const file = files[url.searchParams.get("path") || ""];
      return file ? ok({ ...file, editable: file.editable && ["draft", "failed"].includes(state.draft.status), draft_revision: state.draft.revision })
        : route.fulfill({ status: 404, json: { detail: "attachment_file_not_found" } });
    }
    if (path === "/drafts/create") {
      state.draft = { ...state.draft, revision: 1, source_ref: String(body.source_ref), source_kind: String(body.source_ref).startsWith("team/") ? "team" : "project" };
      return ok({ draft: state.draft });
    }
    if (path === "/drafts/update" || path === "/drafts/file") {
      if (body.expected_revision !== state.draft.revision) return conflict();
      const revision = state.draft.revision + 1;
      if (path === "/drafts/file") {
        const file = files[String(body.path)];
        if (!file?.editable) return route.fulfill({ status: 422, json: { detail: "binary_or_large_file" } });
        files[file.path] = { ...file, content: String(body.body), size: new TextEncoder().encode(String(body.body)).length, sha256: "f".repeat(64), draft_revision: revision };
      }
      state.draft = { ...state.draft, revision,
        subject: typeof body.subject === "string" ? body.subject : state.draft.subject,
        body: typeof body.body === "string" && path !== "/drafts/file" ? body.body : state.draft.body,
        recipients: Array.isArray(body.recipients) ? body.recipients.map(String) : state.draft.recipients,
        attachments: state.draft.attachments.map((attachment) => ({ ...attachment, digest: String(revision).repeat(64).slice(0, 64),
          files: attachment.files.map((file) => ({ ...file, sha256: files[file.path]!.sha256, size: files[file.path]!.size })) })) };
      return ok({ draft: state.draft });
    }
    if (path === "/drafts/send") {
      if (!enabled || !canSend) return route.fulfill({ status: 403, json: { detail: "bound_owner_required" } });
      if (body.expected_revision !== state.draft.revision || body.confirmed_digest !== state.draft.attachments[0]!.digest) return conflict();
      if (state.sendCommittedFailure) {
        state.centerAcceptedShare = true;
        state.draft = { ...state.draft, revision: state.draft.revision + 1, status: "unknown", send_intent_id: "accepted-intent",
          error: "private_send_receipt_failed" };
        return route.fulfill({ status: 503, json: { error: "private_send_receipt_failed", committed: true, retry_safe: false,
          result: { kind: "share", share_id: "share-accepted", intent_id: "accepted-intent" } } });
      }
      state.draft = { ...state.draft, revision: state.draft.revision + 1, status: "sent", share_id: "share-sent", send_intent_id: state.draft.send_intent_id || "same-intent" };
      return ok({ draft: state.draft, item: { ...share, id: "share-sent", sender_account_id: "oc-owner",
        source_instance_id: "local-instance", recipients: state.draft.recipients, subject: state.draft.subject, body: state.draft.body,
        draft_id: state.draft.id, draft_revision: Number(body.expected_revision), intent_id: state.draft.send_intent_id } });
    }
    if (path === "/drafts/delete") {
      if (body.expected_revision !== state.draft.revision) return conflict();
      state.deleted = true; return ok({ deleted: true });
    }
    if (path === "/mailbox") return ok({ schema: "oc.share-mailbox/1", folder: url.searchParams.get("folder"),
      items: (url.searchParams.get("folder") === "inbox" ? [share]
        : state.centerAcceptedShare ? [{ ...share, id: "share-accepted", subject: state.draft.subject, intent_id: "accepted-intent" }]
        : state.draft.status === "sent" ? [{ ...share, id: "share-sent" }] : []).map(withLocal), next_cursor: null });
    if (path === "/item") return ok({ item: withLocal(url.searchParams.get("share_id") === "share-accepted"
      ? { ...share, id: "share-accepted", sender_account_id: "oc-owner", subject: state.draft.subject, body: state.draft.body,
        recipients: state.draft.recipients, intent_id: "accepted-intent" } : share) });
    if (path === "/catalog") {
      const query = url.searchParams.get("query") || "", harness = url.searchParams.get("harness") || "";
      const terms = query.toLocaleLowerCase().split(/\s+/).filter(Boolean);
      return ok({ source: "bundled-private-Team", entries: catalog.filter((entry) => terms.every((term) => `${entry.id} ${entry.name} ${entry.description} ${entry.scenario}`.toLocaleLowerCase().includes(term))
        && (!harness || entry.harnesses.includes(harness))).map((entry) => ({ ...entry, installed: state.installed.has(entry.id) })) });
    }
    if (path === "/import/preview" && method === "GET") {
      const saved = previews.get(url.searchParams.get("id") || "");
      return saved ? ok({ preview: presentPreview(saved) }) : route.fulfill({ status: 404, json: { error: "local_preview_not_found" } });
    }
    if (path === "/import/preview" || path === "/catalog/preview") {
      const entry = path === "/catalog/preview" ? String(body.entry_id) : undefined;
      if (!entry) {
        const applied = [...previews.values()].reverse().find((saved) => !saved.entry && saved.result
          && (!body.target_slug || saved.preview.target_slug === body.target_slug));
        if (applied) { rememberLocal(applied.preview, applied.result!); return ok({ preview: presentPreview(applied) }); }
      }
      const preview = makePreview(entry ? "team" : "project", entry ? null : String(body.target_slug || "friend-shared"), entry);
      previews.set(preview.id, { preview, ...(entry ? { entry } : {}) });
      if (!entry) rememberLocal(preview, null);
      return ok({ preview });
    }
    if (path === "/import/commit") {
      const saved = previews.get(String(body.preview_id));
      if (!saved || saved.preview.digest !== body.expected_digest || !saved.preview.can_commit) return conflict();
      if (saved.result) return ok({ result: saved.result, replayed: true });
      if (saved.preview.kind === "team" && state.publicationPending > 0) {
        state.publicationPending--; saved.publicationPending = true;
        if (saved.entry) state.installed.add(saved.entry);
        else rememberLocal(saved.preview, null, true);
        return route.fulfill({ status: 503, json: {
          error: "team_import_accepted_publication_pending_retry_the_same_preview", committed: true, retry_safe: true,
          result: { kind: "team", status: "accepted", message: "Accepted definitions; publication still pending." },
        } });
      }
      const result: ImportResult = { kind: saved.preview.kind, status: state.importStatus,
        ...(saved.preview.kind === "project" ? { project_ref: `project://${saved.preview.target_slug}` } : {}),
        ...(state.importStatus === "partial" ? { written: ["notes/shared.md"], message: "Project remains paused; import stopped: OSError." } : {}) };
      if (saved.entry) state.installed.add(saved.entry);
      if (state.importCommittedFailure) {
        saved.unconfirmed = true;
        if (!saved.entry) rememberLocal(saved.preview, null, true);
        return route.fulfill({ status: 503, json: {
          error: "private_import_receipt_failed", committed: true, retry_safe: false,
          result: { ...result, written: saved.preview.kind === "project" ? ["notes/shared.md"] : [] },
        } });
      }
      saved.result = result; saved.unconfirmed = false;
      if (!saved.entry) rememberLocal(saved.preview, result);
      return ok({ result, ...(saved.publicationPending ? { replayed: true } : {}) });
    }
    return route.fulfill({ status: 404, json: { detail: `Unknown sharing fixture ${path}` } });
  });
  await page.route("**/v1/account/self", (route) => route.fulfill({ json: { ok: true,
    account: { id: "e2e", role: "owner", tenant_role: "owner", status: "active", display_name: "Private Builder" },
    identity: { email: "builder@example.com", display_name: "Private Builder" }, projects: ["algorithm_practice"] } }));
  return state;
}

export function seedLocalShareReceipt(state: Awaited<ReturnType<typeof mockSharingApi>>, options: {
  readonly state?: ShareLocalRecord["state"];
  readonly id?: string;
  readonly target?: string;
  readonly expired?: boolean;
  readonly kind?: "project" | "team";
  readonly result?: ImportResult | null;
} = {}) {
  const status = options.state || "imported", kind = options.kind || "project", id = options.id || "preview-remembered";
  const target = kind === "project" ? options.target || "remembered-project" : null;
  const result = options.result !== undefined ? options.result
    : ["imported", "partial"].includes(status) ? { kind, status: status === "partial" ? "partial" : "imported",
      ...(target ? { project_ref: `project://${target}` } : { revision: "12" }),
      ...(status === "partial" ? { message: "Project remains paused; inspect existing material." } : {}) } : null;
  const preview: ImportPreview = {
    id, kind, source_ref: kind === "project" ? "project://source" : "team/shared-expert", target_slug: target,
    files: [{ path: kind === "project" ? "notes/shared.md" : "team/expert/role.yaml", size: 80, sha256: "d".repeat(64), action: "create" }],
    dependencies: [], conflicts: status === "failed" ? ["local_import_failed"] : [], can_commit: status !== "failed",
    digest: "e".repeat(64), expires_at: options.expired ? "2020-01-01T00:00:00Z" : "2099-01-01T00:00:00Z",
  };
  state.previews.set(id, { preview, ...(result ? { result } : {}), ...(status === "unconfirmed" ? { unconfirmed: true } : {}) });
  state.local = { state: status, instance_id: state.instanceId, preview_id: id, result,
    preview_expired: options.expired === true, package_digest: "b".repeat(64) };
  return preview;
}
