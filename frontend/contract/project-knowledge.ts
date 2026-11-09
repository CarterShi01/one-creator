import type { ProjectDocumentGenre, ProjectDocumentLocation, ProjectDocumentTarget } from "./project-documents.js";

export type KnowledgePromotionState = "pending" | "rejected" | "approved" | "applied";

export interface KnowledgePromotion {
  schema_version: "oc.project-knowledge-promotion/1";
  promotion_id: string;
  project: string;
  task_id: string;
  task_ref: string;
  state: KnowledgePromotionState;
  revision: number;
  idempotency_key: string;
  genre: ProjectDocumentGenre;
  path: string;
  title: string;
  draft_ref: string;
  source_refs: string[];
  target_ref: string;
  target_location: ProjectDocumentLocation;
  target: ProjectDocumentTarget;
  policy: { policy_id: string; version: number; approval: string };
  requested_by: string;
  created_at: string;
  updated_at: string;
  decided_by?: string | null;
  decided_at?: string | null;
  decision_note?: string | null;
  application_manifest?: null | {
    manifest_digest: string; relative_path: string; workspace_ref?: string | null;
    machine_ref?: string | null; workspace?: string | null; document_digest: string;
  };
  receipt?: Record<string, unknown> | null;
}

export interface KnowledgePromotionPage {
  project: string;
  count: number;
  promotions: KnowledgePromotion[];
  next_cursor: string | null;
}

export interface KnowledgePromotionDetail {
  ok: true;
  promotion: KnowledgePromotion;
  draft?: { ref: string; content: string; bytes: number; etag: string; truncated: boolean };
  application_body?: string;
}
