export const PROJECT_DOCUMENT_GENRES = [
  "product", "design", "adr", "research", "runbook", "reference",
] as const;
export type ProjectDocumentGenre = (typeof PROJECT_DOCUMENT_GENRES)[number];
export interface ProjectResourceCuration {
  receipt_ref: string;
  etag: string;
}
export interface ProjectResourceOrigin {
  kind: "local" | "imported" | "work_result";
  source_refs: string[];
  source_version?: string | null;
  source_etag?: string | null;
  package_digest?: string | null;
  source_curation?: ProjectResourceCuration | null;
  draft_edited?: boolean;
}
export interface ProjectResourceMetadata {
  revision: number;
  doc_type: string | null;
  tags: string[];
  provenance: ProjectResourceOrigin & { lineage?: ProjectResourceOrigin[] };
  curation: ProjectResourceCuration | null;
  curation_state: "not_curated" | "curated" | "modified_after_curation";
  deleted: boolean;
  history_path?: string;
}
export interface ProjectResourceMetadataUpdate {
  ref: string;
  expected_revision: number;
  doc_type?: string | null;
  tags?: string[];
  provenance?: ProjectResourceMetadata["provenance"];
}
export interface ProjectDocumentEntry {
  ref: string; name: string; kind: "collection" | "directory" | "file";
  bytes?: number; etag?: string; updated_at?: number;
  /** Operation eligibility is reported by the Project owner, never inferred from folder names. */
  editable?: boolean;
  metadata?: ProjectResourceMetadata;
  space_path?: string;
}
export interface ProjectDocumentListing {
  ref: string; kind: string; entries: ProjectDocumentEntry[];
  writable?: boolean; count?: number; truncated?: boolean;
}
export interface ProjectDocumentBody {
  ref: string; content: string; bytes: number; etag: string; truncated: boolean;
  encoding?: "utf-8" | "base64"; mime_type?: string;
  content_bytes?: number; historical?: boolean; metadata?: ProjectResourceMetadata;
}
export interface ProjectResourceMutation {
  ref: string; name?: string; kind?: "directory" | "file";
  bytes?: number; etag?: string;
  /** Captured inside one owner lock; before must match the reviewed revision before accepting after. */
  metadata_before_revision?: number;
  metadata_revision?: number;
  metadata_changed?: boolean;
  /** Recycling: the space history entries that keep the removed files. */
  history?: string[];
  /** Grouped directory version entries understood by the Project history restore peer API. */
  directory_history?: string[];
  /** Directory structure to recreate before restoring the retained file versions. */
  directories?: string[];
}
export interface ProjectContextCandidate {
  ref: string; name: string; path: string; kind: "directory" | "file";
  etag?: string; doc_type?: string | null; tags?: string[];
}
export interface ProjectContextCandidates {
  candidates: ProjectContextCandidate[]; truncated: boolean; mode: "metadata";
  subject?: { ref: string; name: string; description: string; description_truncated?: boolean; parent: string | null };
}
export interface ProjectResourceHit {
  ref: string; name: string; snippet: string; score: number;
  scope: "project-resource" | "project-context" | "project" | "task";
  project: string;
}
export interface ProjectResourceSearch {
  query: string; mode: "semantic"; hits: ProjectResourceHit[]; count: number;
}

/** The page's lifecycle buttons for one Project (POST /v1/projects/{pause,resume,archive}). */
export type ProjectLifecycleAction = "pause" | "resume" | "archive";

export interface ProjectLifecycleResult {
  readonly ok: boolean;
  readonly slug: string;
  readonly status: "active" | "paused" | "archived";
  readonly revision: number;
}
