import type { HomeAccountView } from "./home.js";

export const SHARING_MAILBOX_SCHEMA = "oc.share-mailbox/1";
export const SHARING_REQUEST_SCHEMA = "oc.sharing-request/1";

export const SHARING_LIMITS = Object.freeze({
  package_max_bytes: 8 * 1024 * 1024,
  json_max_bytes: 12 * 1024 * 1024,
  body_max_bytes: 64 * 1024,
  subject_max_chars: 160,
  recipients_max: 10,
  expires_max_days: 30,
  expires_default_days: 7,
  signature_window_seconds: 300,
  confirmation_max_age_seconds: 300,
  mailbox_default_limit: 20,
  mailbox_max_limit: 100,
  preview_max_text_bytes: 64 * 1024,
});

export interface ShareHumanConfirmation {
  readonly draft_revision: number;
  readonly package_digest: string;
  readonly confirmed_at: string;
}

export interface ShareSendInput {
  readonly intent_id: string;
  readonly draft_id: string;
  readonly draft_revision: number;
  readonly recipients: readonly string[];
  readonly subject: string;
  readonly body: string;
  readonly package_base64: string;
  readonly package_digest: string;
  readonly expires_in_days?: number;
  readonly human_confirmation: ShareHumanConfirmation;
}

export interface ShareRecord {
  readonly id: string;
  /** Derived at the HTTP boundary; older centers do not supply a viewer URL. */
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
}

export interface ShareSendResult {
  readonly item: ShareRecord;
  readonly replayed: boolean;
}

export type ShareFolder = "inbox" | "sent";

export interface ShareMailbox {
  readonly schema: typeof SHARING_MAILBOX_SCHEMA;
  readonly folder: ShareFolder;
  readonly items: readonly ShareRecord[];
  readonly next_cursor: string | null;
}

export interface SharePackage {
  readonly package_base64: string;
  readonly digest: string;
  readonly size: number;
}

export interface SharePackageFile {
  readonly path: string;
  readonly size: number;
  readonly sha256: string;
  readonly media_type: string;
}

export interface SharePackagePreview {
  readonly kind: "project" | "team";
  readonly source: { readonly ref: string; readonly title: string; readonly revision: string };
  readonly created_at: string;
  readonly files: readonly SharePackageFile[];
  readonly dependencies: readonly {
    readonly ref: string;
    readonly version: string | null;
    readonly required: boolean;
  }[];
  readonly file: {
    readonly path: string;
    readonly state: "text" | "binary" | "too_large";
    readonly text: string | null;
  } | null;
}

export type ShareSendStatus = {
  readonly state: "accepted";
  readonly item: ShareRecord;
} | {
  readonly state: "not_found";
};

export interface SharingStatus {
  readonly enabled: boolean;
  readonly account: HomeAccountView | null;
  readonly instance_id: string | null;
  readonly limits: typeof SHARING_LIMITS;
}
