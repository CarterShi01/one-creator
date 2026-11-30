/** Private-instance Account sharing. Nothing is uploaded until the person sends. */
export interface SharingStatus {
  readonly enabled: boolean;
  readonly can_send: boolean;
  readonly reason: string | null;
  readonly account: { readonly id: string; readonly email: string; readonly display_name: string } | null;
  readonly instance_id: string | null;
  readonly limits: { readonly package_bytes: number; readonly body_bytes: number; readonly recipients: number };
}

export interface PackageFile {
  readonly path: string;
  readonly size: number;
  readonly sha256: string;
  readonly media_type: string;
}

export interface ShareAttachment {
  readonly name: string;
  readonly digest: string;
  readonly size: number;
  readonly file_count: number;
  readonly files: readonly PackageFile[];
  readonly source_ref: string;
  readonly source_revision: string;
  readonly draft_edits?: readonly string[];
}

export interface DraftFile {
  readonly path: string;
  readonly size: number;
  readonly sha256: string;
  readonly content: string;
  readonly encoding: "utf-8" | "base64";
  readonly truncated: boolean;
  readonly editable: boolean;
  readonly draft_revision: number;
}

export interface EditDraftFile {
  readonly draft_id: string;
  readonly expected_revision: number;
  readonly path: string;
  readonly body: string;
}

export type DraftStatus = "draft" | "sending" | "sent" | "failed" | "unknown";
export interface DraftRecord {
  readonly id: string;
  readonly revision: number;
  readonly owner_ref: string;
  readonly source_ref: string;
  readonly source_kind: "project" | "team";
  readonly source_title: string;
  readonly subject: string;
  readonly body: string;
  readonly recipients: readonly string[];
  readonly attachments: readonly ShareAttachment[];
  readonly status: DraftStatus;
  readonly created_at: string;
  readonly updated_at: string;
  readonly send_intent_id: string | null;
  readonly share_id: string | null;
  readonly error: string | null;
}

export interface ShareRecord {
  readonly id: string;
  readonly share_url?: string;
  readonly sender_account_id: string;
  readonly source_instance_id: string;
  readonly recipients: readonly string[];
  readonly subject: string;
  readonly body: string;
  readonly package_digest: string;
  readonly package_size: number;
  readonly created_at: string;
  readonly expires_at: string;
  readonly revoked_at: string | null;
  readonly draft_id: string;
  readonly draft_revision: number;
  readonly intent_id: string;
  readonly local?: ShareLocalRecord;
}

export type ShareLocalState = "not_downloaded" | "downloaded" | "unconfirmed" | "imported" | "partial" | "failed";
export interface ShareLocalRecord {
  readonly state: ShareLocalState;
  readonly instance_id: string;
  readonly preview_id: string | null;
  readonly result: ImportResult | null;
  readonly preview_expired: boolean;
  readonly package_digest?: string;
}

export type MailboxFolder = "inbox" | "sent";
export interface ShareMailbox {
  readonly schema: "oc.share-mailbox/1";
  readonly folder: MailboxFolder;
  readonly items: readonly ShareRecord[];
  readonly next_cursor: string | null;
}

export interface ImportPreview {
  readonly id: string;
  readonly kind: "project" | "team";
  readonly source_ref: string;
  readonly target_slug: string | null;
  readonly files: readonly { readonly path: string; readonly size: number; readonly sha256: string; readonly action: string }[];
  readonly dependencies: readonly { readonly ref: string; readonly resolved: boolean }[];
  readonly conflicts: readonly string[];
  readonly can_commit: boolean;
  readonly digest: string;
  readonly expires_at: string;
  readonly result?: ImportResult | null;
}

export interface ImportResult {
  readonly kind: "project" | "team";
  readonly status: string;
  readonly project_ref?: string;
  readonly draft_ids?: readonly string[];
  readonly message?: string;
  readonly written?: readonly string[];
  readonly revision?: string | number;
}

export interface ImportCommitResponse {
  readonly result: ImportResult;
  readonly replayed?: boolean;
}

export type SharingCommittedResult =
  | { readonly kind: "share"; readonly share_id: string; readonly intent_id: string }
  | {
    readonly kind: "project" | "team";
    readonly status?: string;
    readonly project_ref?: string;
    readonly draft_ids?: readonly string[];
    readonly message?: string;
    readonly written?: readonly string[];
  };

/** Error projection only. Missing result data never makes a committed mutation safe to retry. */
export interface SharingCommittedFailure {
  readonly error: string;
  readonly committed: true;
  readonly retry_safe: boolean;
  readonly result?: SharingCommittedResult;
}

export interface ExpertCatalogEntry {
  readonly id: string;
  readonly name: string;
  readonly description: string;
  readonly scenario: string;
  readonly harnesses: readonly string[];
  readonly version: string;
  readonly license: string;
  readonly installed: boolean;
  readonly package_digest: string;
  readonly source: string;
  /** What joining adds: one member, and whether work can be assigned to it. */
  readonly adds?: { readonly member: string; readonly assignable: boolean };
  /** What the Team must already have; `met` is null when the Team could not be read. */
  readonly requires?: readonly { readonly kind: "execution"; readonly name: string; readonly met: boolean | null }[];
  /** Every requirement is known to be met. */
  readonly ready?: boolean;
}

export interface ExpertCatalog {
  readonly entries: readonly ExpertCatalogEntry[];
  readonly source: string;
}

export interface CreateShareDraft {
  readonly source_ref: string;
  readonly paths?: readonly string[];
  readonly recipients?: readonly string[];
  readonly subject?: string;
  readonly body?: string;
}

export interface UpdateShareDraft {
  readonly draft_id: string;
  readonly expected_revision: number;
  readonly subject?: string;
  readonly body?: string;
  readonly recipients?: readonly string[];
  readonly refresh_attachment?: boolean;
}

export interface SendShareDraft {
  readonly draft_id: string;
  readonly expected_revision: number;
  readonly confirmed_digest: string;
  readonly expires_in_days?: number;
}
