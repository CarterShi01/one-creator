export const PROJECT_DOCUMENT_GENRES = [
  "product", "design", "adr", "research", "runbook", "reference",
] as const;
export type ProjectDocumentGenre = (typeof PROJECT_DOCUMENT_GENRES)[number];
export type ProjectDocumentLocation = "project-resource" | "project-git";

export interface GenreDocumentPolicy { enabled: boolean; location: ProjectDocumentLocation; }
export interface ProjectDocumentPolicy {
  version: 1; enabled: boolean;
  product: GenreDocumentPolicy; design: GenreDocumentPolicy; adr: GenreDocumentPolicy;
  research: GenreDocumentPolicy; runbook: GenreDocumentPolicy; reference: GenreDocumentPolicy;
}
export interface ProjectDocumentPolicyView {
  project: string; revision: number; document_policy: ProjectDocumentPolicy;
}
export interface ProjectDocumentEntry {
  ref: string; name: string; kind: "collection" | "directory" | "file";
  enabled?: boolean; location?: ProjectDocumentLocation; bytes?: number;
  etag?: string; updated_at?: number;
}
export interface ProjectDocumentListing {
  ref: string; kind: string; entries: ProjectDocumentEntry[];
  legacy_location?: boolean; target?: ProjectDocumentTarget;
}
export interface ProjectDocumentTarget {
  ref: string; genre: ProjectDocumentGenre; enabled: boolean;
  location: ProjectDocumentLocation;
  access: "project-context-api" | "agent-native-workspace";
  relative_path: string; storage_ref?: string; workspace_ref?: string | null;
  machine_ref?: string | null; workspace?: string | null; available?: boolean;
}
export interface ProjectDocumentBody {
  ref: string; content: string; bytes: number; etag: string; truncated: boolean;
  encoding?: "utf-8" | "base64"; mime_type?: string;
}
export interface ProjectResourceMutation {
  ref: string; name?: string; kind?: "directory" | "file";
  bytes?: number; etag?: string; trash_id?: string; deleted_at?: string;
}
export interface ProjectResourceHit {
  ref: string; name: string; snippet: string; score: number;
  scope: "project-resource" | "project-context" | "project" | "task";
  project: string;
}
export interface ProjectResourceSearch {
  query: string; mode: "semantic"; hits: ProjectResourceHit[]; count: number;
}
