import type { DraftFile, DraftRecord, EditDraftFile, ImportPreview, ImportResult, SendShareDraft, ShareLocalRecord, SharingCommittedFailure, SharingCommittedResult, SharingStatus } from "@oc/contract/sharing";
import { CockpitApiError } from "@frontend/frontend-core";

export const DRAFT_STATUS_LABEL = { draft: "草稿", sending: "发送中", sent: "已发送", failed: "失败", unknown: "结果待确认" } as const;

export function projectSharePath(path: string): string {
  return path;
}

export function shareDraftHref(id: string, path = ""): string {
  return `/cockpit?${new URLSearchParams({ v: "user", user_view: "sent", draft: id, ...(path ? { draft_path: path } : {}) })}`;
}

export function shareClientHref(instanceId: string | null | undefined, shareId: string, origin: string): string | null {
  if (!instanceId || !/^[A-Za-z0-9._~-]{1,128}$/.test(instanceId) || !/^share_[A-Za-z0-9_-]{24}$/.test(shareId)) return null;
  let url: URL;
  try { url = new URL(origin); } catch { return null; }
  if (url.username || url.password || url.search || url.hash || url.pathname !== "/"
      || url.protocol !== "https:" && !(url.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname))) return null;
  return `contextoctopus://import-share?${new URLSearchParams({ instance: instanceId, share: shareId, origin: url.origin })}`;
}

export function draftResourceRef(id: string): string {
  return `/v1/account/sharing/draft?id=${encodeURIComponent(id)}`;
}

export function draftAgentTask(draft: Pick<DraftRecord, "id" | "revision">, task: string): string {
  if (!task.trim()) throw new Error("请填写希望 Agent 完成的修改任务。");
  return `资源 ref：${draftResourceRef(draft.id)}\nrevision：${draft.revision}\n任务：${task.trim()}\n只修改同一份 Account 分享草稿；先读取当前版本，写入时使用 expected_revision。不要发送，不要创建另一份副本；完成后交给我在用户中心核对并亲自发送。`;
}

export function parseShareRecipients(value: string): readonly string[] {
  return [...new Set(value.split(/[\s,，;；]+/u).map((part) => part.trim()).filter(Boolean))];
}

export function draftValidation(subject: string, body: string, recipients: readonly string[], limits: SharingStatus["limits"]): string {
  if (!subject.trim()) return "请填写主题。";
  if (new TextEncoder().encode(body).length > limits.body_bytes) return `正文超过 ${limits.body_bytes} 字节上限。`;
  if (recipients.length > limits.recipients) return `最多填写 ${limits.recipients} 个收件账号。`;
  if (recipients.some((value) => value.includes("@") || Array.from(value).some((char) => {
    const code = char.charCodeAt(0);
    return code < 32 || (code >= 127 && code <= 159);
  }))) return "这里要填对方的 OC 账号 ID，不是邮箱。对方可在「用户中心 › 账号信息」里复制。";
  return "";
}

export function attachmentDigest(draft: Pick<DraftRecord, "attachments">): string {
  const attachment = draft.attachments[0];
  if (draft.attachments.length !== 1 || !attachment?.digest) throw new Error("无法确认单一资源包的摘要，请重新生成草稿。");
  return attachment.digest;
}

export interface SendReview { readonly revision: number; readonly digest: string; }

export const DRAFT_FILE_BYTES = 1024 * 1024;
export function draftFileEditRequest(draft: Pick<DraftRecord, "id" | "revision">, file: DraftFile, body: string): EditDraftFile {
  if (file.encoding !== "utf-8" || file.truncated || !file.editable || file.size > DRAFT_FILE_BYTES) {
    throw new Error("此附件不是完整的可编辑文本，不能保存文本修改。");
  }
  if (file.draft_revision !== draft.revision) throw new Error("附件对应的草稿版本已改变，请重新读取草稿后再编辑。");
  if (body.includes("\0") || new TextEncoder().encode(body).length > DRAFT_FILE_BYTES) throw new Error("附件文本必须不含空字符，且不超过 1 MiB。");
  return { draft_id: draft.id, expected_revision: file.draft_revision, path: file.path, body };
}

export function reviewedSendRequest(draft: DraftRecord, review: SendReview, expiresInDays = 7): SendShareDraft {
  if (draft.status === "sent" || draft.status === "sending") throw new Error("这份草稿已发送或正在发送，请先重新读取结果。");
  if (review.revision !== draft.revision || review.digest !== attachmentDigest(draft)) throw new Error("草稿版本或附件已改变，请重新核对后发送。");
  if (!draft.recipients.length) throw new Error("请先保存至少一个收件账号。");
  if (!Number.isInteger(expiresInDays) || expiresInDays < 1 || expiresInDays > 30) throw new Error("有效期应为 1 至 30 天。");
  return { draft_id: draft.id, expected_revision: review.revision, confirmed_digest: review.digest, expires_in_days: expiresInDays };
}

export const SHARE_LOCAL_LABELS = {
  not_downloaded: "尚未下载", downloaded: "已下载，还没导入", unconfirmed: "结果待确认",
  imported: "已导入", partial: "只导入了一部分", failed: "没有导入成功",
} as const;

export function shareLocalLabel(local: ShareLocalRecord | undefined): string {
  return local ? SHARE_LOCAL_LABELS[local.state] ?? "状态未知" : "状态未读到";
}

export function shareLocalNeedsReview(local: ShareLocalRecord | undefined): boolean {
  return local?.state === "unconfirmed" || local?.state === "partial" || local?.state === "failed";
}

export function shareLocalReviewMessage(local: ShareLocalRecord): string {
  if (local.state === "partial") return "只导入了一部分，请对照已写入的内容确认。";
  if (local.state === "unconfirmed") return "上次导入的结果还没确认，可能已经写入了内容；请先去看结果，不要再导入一次。";
  if (local.state === "failed") return "上次导入没有成功，但可能已经写入了一部分；请先去看结果再决定。";
  return "";
}

export function shareLocalHasChanges(local: ShareLocalRecord | undefined): boolean {
  return Boolean(local && (["imported", "partial", "unconfirmed"].includes(local.state) || local.result));
}

export function shareLocalProjectSlug(local: ShareLocalRecord | undefined): string {
  const ref = local?.result?.kind === "project" ? local.result.project_ref : undefined;
  return ref?.startsWith("project://") ? ref.slice("project://".length) : "";
}

export function storedImportResult(preview: ImportPreview, local?: ShareLocalRecord): ImportResult | null {
  return preview.result ?? (local?.preview_id === preview.id ? local.result : null);
}

export function importNeedsLocalReview(preview: ImportPreview, local?: ShareLocalRecord): boolean {
  return local?.preview_id === preview.id && shareLocalHasChanges(local);
}

export function explicitCopyTarget(value: string, existingSlug: string): string {
  const target = value.trim();
  if (!target) throw new Error("请给新项目填一个标识。");
  if (existingSlug && target === existingSlug) throw new Error("这个标识和已导入的项目相同，请换一个。");
  return target;
}

export function importCanCommit(preview: ImportPreview, now = Date.now(), local?: ShareLocalRecord): boolean {
  return !storedImportResult(preview, local) && !importNeedsLocalReview(preview, local)
    && preview.can_commit && !preview.conflicts.length && preview.dependencies.every((dependency) => dependency.resolved)
    && Number.isFinite(Date.parse(preview.expires_at)) && Date.parse(preview.expires_at) > now;
}

export const TEAM_PUBLICATION_PENDING = "team_import_accepted_publication_pending_retry_the_same_preview";

export function sharingCommittedFailure(error: unknown): SharingCommittedFailure | null {
  const details = error instanceof CockpitApiError ? error.details : undefined;
  if (details?.committed !== true) return null;
  const raw = details.result && typeof details.result === "object" && !Array.isArray(details.result)
    ? details.result as Readonly<Record<string, unknown>> : {};
  const strings = (value: unknown): value is readonly string[] => Array.isArray(value) && value.every((item) => typeof item === "string");
  let result: SharingCommittedResult | undefined;
  if (raw.kind === "share" && typeof raw.share_id === "string" && raw.share_id && typeof raw.intent_id === "string" && raw.intent_id) {
    result = { kind: "share", share_id: raw.share_id, intent_id: raw.intent_id };
  } else if (raw.kind === "project" || raw.kind === "team") {
    result = {
      kind: raw.kind,
      ...(typeof raw.status === "string" ? { status: raw.status } : {}),
      ...(typeof raw.project_ref === "string" ? { project_ref: raw.project_ref } : {}),
      ...(typeof raw.message === "string" ? { message: raw.message } : {}),
      ...(strings(raw.draft_ids) ? { draft_ids: raw.draft_ids } : {}),
      ...(strings(raw.written) ? { written: raw.written } : {}),
    };
  }
  return {
    error: typeof details.error === "string" ? details.error : error instanceof Error ? error.message : "postcommit_receipt_failed",
    committed: true, retry_safe: details.retry_safe === true,
    ...(result ? { result } : {}),
  };
}

export function authoritativeSharingRefusal(error: unknown): boolean {
  return error instanceof CockpitApiError && error.status >= 400 && error.status < 500 && ![408, 429].includes(error.status);
}

export function canRetryAcceptedTeamPreview(
  failure: SharingCommittedFailure | null,
  original: Pick<ImportPreview, "id" | "digest">,
  current: Pick<ImportPreview, "id" | "digest">,
): boolean {
  return failure?.committed === true && failure.retry_safe && failure.error === TEAM_PUBLICATION_PENDING && failure.result?.kind === "team"
    && Boolean(original.id && original.digest) && original.id === current.id && original.digest === current.digest;
}

export function sharingCommittedMessage(committed: SharingCommittedFailure): string {
  if (committed.result?.kind === "share") return "这份分享已经发出，只是这台 OC 还没拿到确认。请到「已发送的分享」里确认，不要另建草稿或再发一次。";
  if (committed.retry_safe && committed.error === TEAM_PUBLICATION_PENDING && committed.result?.kind === "team") return "新成员已经接纳，但还没有生效。请在这份预览上点重试，不要重新预览或再导入一次。";
  if (committed.result?.kind === "project") return "项目已经写入了内容，只是结果还没确认回来。请打开项目对照已写入的文件，不要再导入一次。";
  if (committed.result?.kind === "team") return "团队已经有改动，只是结果还没确认回来。请到「我的团队」确认，不要再导入一次。";
  return "这次操作已经生效，只是结果还没确认回来。请先查看现有结果，不要直接重试或另建一份。";
}

/** What a refusal means to the person; the code stays visible for support. */
const REFUSALS: Readonly<Record<number, string>> = {
  400: "请求的内容不对，请检查后再试。",
  401: "登录已失效，请重新登录。",
  403: "你没有权限做这件事。",
  404: "没有找到，可能已被删除，或你无权查看。",
  409: "内容刚被改过，请重新读取后再试。",
  410: "这份分享已撤回或已过期。",
  413: "内容太大，超过了上限。",
};

export function sharingFailure(error: unknown): string {
  const committed = sharingCommittedFailure(error);
  if (committed) return sharingCommittedMessage(committed);
  if (authoritativeSharingRefusal(error) && error instanceof CockpitApiError) {
    const plain = REFUSALS[error.status] ?? "这个请求被拒绝了。";
    return `${plain}（HTTP ${error.status}：${error.message}）`;
  }
  return error instanceof Error && error.message ? error.message : "请求没有完成，请重新读取后再试。";
}
