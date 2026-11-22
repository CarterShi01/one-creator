export const PROJECT_DOCUMENT_GENRES = [
  "product", "design", "adr", "research", "runbook", "reference",
] as const;
export type ProjectDocumentGenre = (typeof PROJECT_DOCUMENT_GENRES)[number];
export interface ProjectDocumentEntry {
  ref: string; name: string; kind: "collection" | "directory" | "file";
  bytes?: number; etag?: string; updated_at?: number;
  /** Top-level folders only: whether the person edits it on the page (the server decides). */
  editable?: boolean;
}
export interface ProjectDocumentListing {
  ref: string; kind: string; entries: ProjectDocumentEntry[];
}
export interface ProjectDocumentBody {
  ref: string; content: string; bytes: number; etag: string; truncated: boolean;
  encoding?: "utf-8" | "base64"; mime_type?: string;
}
export interface ProjectResourceMutation {
  ref: string; name?: string; kind?: "directory" | "file";
  bytes?: number; etag?: string;
  /** Recycling: the space history entries that keep the removed files. */
  history?: string[];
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
