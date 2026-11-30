import { createHash, randomBytes } from "node:crypto";
import {
  SHARING_LIMITS, SHARING_MAILBOX_SCHEMA,
  type ShareFolder, type ShareMailbox, type SharePackage, type SharePackagePreview, type ShareRecord,
  type ShareSendResult, type ShareSendStatus, type SharingStatus,
} from "../../contract/sharing.js";
import type { HomeRepository } from "../home/repository.js";
import type { SharingPrincipal } from "./auth.js";
import { SharingError, sharingStorageError } from "./errors.js";
import { shareTerminalAt, type SharingRepository, type SharingState, type StoredShare } from "./repository.js";
import { resourcePreview } from "./resource-preview.js";

const SEND_FIELDS = [
  "intent_id", "draft_id", "draft_revision", "recipients", "subject", "body",
  "package_base64", "package_digest", "expires_in_days", "human_confirmation",
];
const DIGEST = /^[a-f0-9]{64}$/;
const ISO_TIMESTAMP = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$/;

interface NormalizedSend {
  readonly intentId: string;
  readonly draftId: string;
  readonly draftRevision: number;
  readonly recipients: readonly string[];
  readonly subject: string;
  readonly body: string;
  readonly packageBytes: Buffer;
  readonly packageDigest: string;
  readonly expiresInDays: number;
  readonly confirmedAt: number;
  readonly contentDigest: string;
}

function object(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function invalid(code = "invalid_sharing_request", detail = "Sharing request fields are invalid."): SharingError {
  return new SharingError(400, code, detail);
}

function identifier(value: unknown, label: string): string {
  if (typeof value !== "string" || !value || value.length > 256
      || /[\u0000-\u0020\u007f]/.test(value)
      || Buffer.from(value, "utf8").toString("utf8") !== value) {
    throw invalid("invalid_sharing_identifier", `${label} must be a nonempty identifier of at most 256 characters.`);
  }
  return value;
}

function normalizeSend(value: unknown): NormalizedSend {
  if (!object(value) || Object.keys(value).some((key) => !SEND_FIELDS.includes(key))) throw invalid();
  const intentId = identifier(value.intent_id, "intent_id");
  const draftId = identifier(value.draft_id, "draft_id");
  if (!Number.isSafeInteger(value.draft_revision) || Number(value.draft_revision) < 1) throw invalid();
  const draftRevision = value.draft_revision as number;
  if (!Array.isArray(value.recipients) || value.recipients.length < 1
      || value.recipients.length > SHARING_LIMITS.recipients_max) {
    throw invalid("invalid_recipients", "Choose between 1 and 10 existing official Account IDs.");
  }
  const recipients = value.recipients.map((id) => identifier(id, "recipient")).sort();
  if (new Set(recipients).size !== recipients.length) {
    throw invalid("invalid_recipients", "Recipient Account IDs must not be repeated.");
  }
  if (typeof value.subject !== "string"
      || [...value.subject].length > SHARING_LIMITS.subject_max_chars
      || Buffer.from(value.subject, "utf8").toString("utf8") !== value.subject) {
    throw invalid("invalid_subject", "Subject must contain at most 160 Unicode characters.");
  }
  if (typeof value.body !== "string"
      || Buffer.from(value.body, "utf8").toString("utf8") !== value.body) throw invalid("invalid_body");
  if (Buffer.byteLength(value.body, "utf8") > SHARING_LIMITS.body_max_bytes) {
    throw new SharingError(413, "sharing_body_too_large", "Sharing body exceeds 64 KiB of UTF-8.");
  }
  if (typeof value.package_base64 !== "string") throw invalid("invalid_package_base64");
  if (value.package_base64.length > Math.ceil(SHARING_LIMITS.package_max_bytes / 3) * 4) {
    throw new SharingError(413, "sharing_package_too_large", "Sharing package exceeds 8 MiB.");
  }
  const packageBytes = Buffer.from(value.package_base64, "base64");
  if (packageBytes.length > SHARING_LIMITS.package_max_bytes) {
    throw new SharingError(413, "sharing_package_too_large", "Sharing package exceeds 8 MiB.");
  }
  if (packageBytes.toString("base64") !== value.package_base64) {
    throw invalid("invalid_package_base64", "Package must be canonical, padded standard base64 without whitespace.");
  }
  if (typeof value.package_digest !== "string" || !DIGEST.test(value.package_digest)) {
    throw invalid("invalid_package_digest", "package_digest must be lowercase SHA-256 hex.");
  }
  if (createHash("sha256").update(packageBytes).digest("hex") !== value.package_digest) {
    throw invalid("package_digest_mismatch", "The package does not match package_digest.");
  }
  const expiresInDays = value.expires_in_days === undefined
    ? SHARING_LIMITS.expires_default_days : value.expires_in_days;
  if (!Number.isSafeInteger(expiresInDays) || Number(expiresInDays) < 1
      || Number(expiresInDays) > SHARING_LIMITS.expires_max_days) {
    throw invalid("invalid_sharing_expiry", "expires_in_days must be an integer between 1 and 30.");
  }
  const confirmation = value.human_confirmation;
  if (!object(confirmation)
      || Object.keys(confirmation).sort().join(",") !== "confirmed_at,draft_revision,package_digest"
      || confirmation.draft_revision !== draftRevision
      || confirmation.package_digest !== value.package_digest
      || typeof confirmation.confirmed_at !== "string" || confirmation.confirmed_at.length > 64
      || !ISO_TIMESTAMP.test(confirmation.confirmed_at)
      || !Number.isFinite(Date.parse(confirmation.confirmed_at))) {
    throw invalid("invalid_human_confirmation", "Confirmation must match this exact draft revision and package digest.");
  }
  const canonicalContent = {
    draft_id: draftId,
    draft_revision: draftRevision,
    recipients,
    subject: value.subject,
    body: value.body,
    package_digest: value.package_digest,
    package_size: packageBytes.length,
    expires_in_days: expiresInDays,
  };
  return {
    intentId, draftId, draftRevision, recipients,
    subject: value.subject, body: value.body, packageBytes,
    packageDigest: value.package_digest,
    expiresInDays: expiresInDays as number,
    confirmedAt: Date.parse(confirmation.confirmed_at),
    contentDigest: createHash("sha256").update(JSON.stringify(canonicalContent), "utf8").digest("hex"),
  };
}

function accessible(state: SharingState, accountId: string, shareId: string): StoredShare {
  const share = state.shares.find((entry) => entry.item.id === shareId);
  if (!share || (share.item.sender_account_id !== accountId && !share.item.recipients.includes(accountId))) {
    throw new SharingError(404, "share_not_found", "Sharing item was not found for this Account.");
  }
  return share;
}

/**
 * What one Account may read of a share. The sender always reads their own
 * record. A recipient reads the message only while the share is live: once it
 * is revoked or expired the same record comes back with its status and with
 * the subject and body emptied, so no client shape changes.
 */
function visible(item: ShareRecord, accountId: string, now: number): ShareRecord {
  if (item.sender_account_id === accountId || shareTerminalAt(item, now) === null) return item;
  return { ...item, subject: "", body: "" };
}

function cursorFor(principal: SharingPrincipal, folder: ShareFolder, item: ShareRecord): string {
  return Buffer.from(JSON.stringify([
    principal.account.id, folder, item.created_at, item.id,
  ]), "utf8").toString("base64url");
}

function cursorAnchor(value: unknown, principal: SharingPrincipal, folder: ShareFolder): readonly [string, string] {
  if (typeof value !== "string" || value.length > 1024 || !/^[A-Za-z0-9_-]+$/.test(value)) {
    throw invalid("invalid_sharing_cursor");
  }
  let decoded: unknown;
  try {
    const bytes = Buffer.from(value, "base64url");
    if (bytes.toString("base64url") !== value) throw invalid();
    decoded = JSON.parse(bytes.toString("utf8")) as unknown;
  } catch { throw invalid("invalid_sharing_cursor"); }
  if (!Array.isArray(decoded) || decoded.length !== 4
      || decoded[0] !== principal.account.id || decoded[1] !== folder
      || typeof decoded[2] !== "string" || typeof decoded[3] !== "string") {
    throw invalid("invalid_sharing_cursor");
  }
  return [decoded[2], decoded[3]];
}

export class SharingService {
  constructor(
    private readonly home: HomeRepository,
    private readonly repository: SharingRepository,
    private readonly clock: () => number = Date.now,
    private readonly random: (size: number) => Buffer = randomBytes,
  ) {}

  status(principal: SharingPrincipal): SharingStatus {
    return {
      enabled: true,
      account: principal.account,
      instance_id: principal.instanceId,
      limits: SHARING_LIMITS,
    };
  }

  send(principal: SharingPrincipal, value: unknown): ShareSendResult {
    if (!principal.instanceId) {
      throw new SharingError(403, "instance_signature_required", "Send is available only through an owned Instance's signed request.");
    }
    const input = normalizeSend(value);
    return this.repository.update((state, packages) => {
      const previous = state.shares.find((share) => (
        share.item.sender_account_id === principal.account.id && share.item.intent_id === input.intentId
      ));
      if (previous) {
        if (previous.content_digest !== input.contentDigest) {
          throw new SharingError(409, "sharing_intent_conflict", "This Account's intent_id was already accepted with different content.");
        }
        return { item: previous.item, replayed: true };
      }
      const now = this.clock();
      if (Math.abs(now - input.confirmedAt) > SHARING_LIMITS.confirmation_max_age_seconds * 1000) {
        throw invalid("human_confirmation_expired", "A new send requires confirmation within the last 300 seconds (300 seconds clock skew).");
      }
      const home = this.home.read();
      if (!home.instances.some((instance) => instance.id === principal.instanceId
          && instance.ownerAccountId === principal.account.id && instance.status === "ready")
          || !home.accounts.some((account) => account.id === principal.account.id)) {
        throw new SharingError(401, "invalid_instance_signature", "Instance ownership is no longer active.");
      }
      if (input.recipients.some((id) => !home.accounts.some((account) => account.id === id))) {
        throw invalid("unknown_recipient", "Every recipient must be an existing official Account ID.");
      }
      const item: ShareRecord = {
        id: `share_${this.random(18).toString("base64url")}`,
        sender_account_id: principal.account.id,
        source_instance_id: principal.instanceId!,
        recipients: input.recipients,
        subject: input.subject,
        body: input.body,
        package_digest: input.packageDigest,
        package_size: input.packageBytes.length,
        created_at: new Date(now).toISOString(),
        expires_at: new Date(now + input.expiresInDays * 24 * 3600 * 1000).toISOString(),
        revoked_at: null,
        draft_id: input.draftId,
        draft_revision: input.draftRevision,
        intent_id: input.intentId,
      };
      packages.write(item.id, input.packageBytes);
      state.shares.push({ item, content_digest: input.contentDigest });
      return { item, replayed: false };
    });
  }

  mailbox(
    principal: SharingPrincipal,
    folderValue: unknown,
    cursor: unknown = null,
    limitValue: unknown = null,
  ): ShareMailbox {
    if (folderValue !== "inbox" && folderValue !== "sent") throw invalid("invalid_sharing_folder");
    const folder: ShareFolder = folderValue;
    let limit: number = SHARING_LIMITS.mailbox_default_limit;
    if (limitValue !== null) {
      if (typeof limitValue !== "string" || !/^[1-9][0-9]{0,2}$/.test(limitValue)
          || Number(limitValue) > SHARING_LIMITS.mailbox_max_limit) throw invalid("invalid_sharing_limit");
      limit = Number(limitValue);
    }
    const anchor = cursor === null ? null : cursorAnchor(cursor, principal, folder);
    const now = this.clock();
    return this.repository.inspect((state) => {
      const items = state.shares.map((share) => share.item).filter((item) => folder === "sent"
        ? item.sender_account_id === principal.account.id : item.recipients.includes(principal.account.id));
      items.sort((left, right) => left.created_at === right.created_at
        ? (left.id < right.id ? 1 : left.id === right.id ? 0 : -1)
        : (left.created_at < right.created_at ? 1 : -1));
      const anchorIndex = anchor
        ? items.findIndex((item) => item.created_at === anchor[0] && item.id === anchor[1]) : -1;
      if (anchor && anchorIndex === -1) throw invalid("invalid_sharing_cursor");
      const page = items.slice(anchorIndex + 1, anchorIndex + 1 + limit)
        .map((item) => visible(item, principal.account.id, now));
      return {
        schema: SHARING_MAILBOX_SCHEMA, folder, items: page,
        next_cursor: anchorIndex + 1 + page.length < items.length
          ? cursorFor(principal, folder, page[page.length - 1]!) : null,
      };
    });
  }

  item(principal: SharingPrincipal, shareIdValue: unknown): { readonly item: ShareRecord } {
    const shareId = identifier(shareIdValue, "share_id");
    const now = this.clock();
    return this.repository.inspect((state) => ({
      item: visible(accessible(state, principal.account.id, shareId).item, principal.account.id, now),
    }));
  }

  private availablePackage(
    principal: SharingPrincipal, shareIdValue: unknown,
  ): { readonly item: ShareRecord; readonly bytes: Buffer } {
    const shareId = identifier(shareIdValue, "share_id");
    return this.repository.inspect((state, packages) => {
      const { item } = accessible(state, principal.account.id, shareId);
      if (item.revoked_at !== null) {
        throw new SharingError(410, "share_revoked", "This share was revoked; previously downloaded copies cannot be recalled.");
      }
      if (Date.parse(item.expires_at) <= this.clock()) {
        throw new SharingError(410, "share_expired", "This share expired and cannot be downloaded.");
      }
      const bytes = packages.read(item.id);
      if (bytes.length !== item.package_size
          || createHash("sha256").update(bytes).digest("hex") !== item.package_digest) {
        throw sharingStorageError();
      }
      return { item, bytes };
    });
  }

  package(principal: SharingPrincipal, shareIdValue: unknown): SharePackage {
    const { item, bytes } = this.availablePackage(principal, shareIdValue);
    return { package_base64: bytes.toString("base64"), digest: item.package_digest, size: bytes.length };
  }

  async preview(
    principal: SharingPrincipal, shareIdValue: unknown, path: string | null,
  ): Promise<{ readonly item: ShareRecord; readonly preview: SharePackagePreview }> {
    const { item, bytes } = this.availablePackage(principal, shareIdValue);
    const preview = await resourcePreview(bytes, path);
    return { item, preview };
  }

  sendStatus(principal: SharingPrincipal, intentValue: unknown): ShareSendStatus {
    const intentId = identifier(intentValue, "intent_id");
    return this.repository.inspect((state) => {
      const share = state.shares.find((entry) => (
        entry.item.sender_account_id === principal.account.id && entry.item.intent_id === intentId
      ));
      return share ? { state: "accepted", item: share.item } : { state: "not_found" };
    });
  }

  revoke(principal: SharingPrincipal, value: unknown): { readonly item: ShareRecord } {
    if (!object(value) || Object.keys(value).join(",") !== "share_id") throw invalid();
    const shareId = identifier(value.share_id, "share_id");
    return this.repository.update((state) => {
      const share = accessible(state, principal.account.id, shareId);
      if (share.item.sender_account_id !== principal.account.id) {
        throw new SharingError(403, "share_sender_required", "Only the sender Account can revoke this share.");
      }
      if (share.item.revoked_at !== null) return { item: share.item };
      const item: ShareRecord = { ...share.item, revoked_at: new Date(this.clock()).toISOString() };
      state.shares = state.shares.map((entry) => entry.item.id === item.id ? { ...entry, item } : entry);
      return { item };
    });
  }
}
