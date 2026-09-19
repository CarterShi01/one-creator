/** Explicit owner-scoped retrieval; never part of metadata page assembly. */
export interface ContentSearchHit {
  readonly ref: string;
  readonly name: string;
  readonly snippet: string;
  readonly score: number;
  readonly path?: string;
  readonly scope?: "global" | "project" | "task" | "project-context";
  readonly project?: string;
}

export interface ContentSearchResult {
  readonly query: string;
  readonly mode: "semantic";
  readonly hits: readonly ContentSearchHit[];
  readonly count: number;
}