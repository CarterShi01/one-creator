/**
 * The notebook contract.
 *
 * Notebook's core value in the cockpit is self-consistency across time. The
 * cockpit's other domains are all about now and should-be: what is running,
 * what should matter, what just happened. None of them answer "what did I
 * already figure out" — so every exception gets re-judged with no memory, and
 * nothing stops the same mistake happening twice.
 *
 * Notebook fills that axis: "don't repeat a mistake" for a person, and a
 * prior for intent fidelity for an agent. It is not a sixth truth domain, it
 * is a layer of prior cutting across the other five.
 *
 * Four touch points: reading (a retrieval tool with citations), writing
 * (capture/deposit in the action plane, this file), noticing (governance
 * exceptions entering the message stream with zero contract change), and
 * browsing (a read-only raw-material tab), plus conversational management by
 * the dedicated Notebook Hermes through OC MCP.
 *
 * The browsing page overturns an earlier "it needs no page of its own"
 * decision. That reasoning was about editing, not browsing — the other three
 * touch points are all agent-facing interfaces, and none of them cover a
 * person opening the raw text. The moment a person needs to look back is
 * exactly while already working in the cockpit, and switching to a separate
 * editor is a context switch the earlier decision never provided a path around.
 *
 * Explicitly out of scope, still true: a direct note editor or markdown rich
 * text widget in the cockpit. Obsidian remains the primary human editor; the
 * Agent tab performs typed Authority mutations while browsing stays read-only,
 * deliberately rendering raw text rather than rich text. Also out of scope: flattening
 * the whole index at once — unbounded content into bounded bandwidth still
 * applies, so browsing uses search plus grouped, collapsed-by-default
 * directories; bodies entering a list response — it stays metadata-only, and
 * bodies go through an on-demand endpoint; and reverse-proxying the external
 * notes tool onto the public side, the same rule that keeps the public
 * cockpit from proxying the private webui.
 */

/**
 * The kind of a capture. All three share the same write path (one L0 tool);
 * they differ only in frontmatter and prior guidance.
 *
 * `fleeting` is a captured thought: zero friction, single turn, no
 * provenance requirement — a fleeting note later refined into a permanent
 * one. `deposit` is surfacing a conclusion: provenance is required, in two
 * stages (the system drafts, a person edits and confirms) — this is the
 * long-hanging promotion gate in the memory plane, and the cockpit is the
 * only place in the system where a person is actively judging something, so
 * it is that gate. `idea` archives an idea that did not qualify, recording
 * why it was judged not worth doing.
 */
export const NOTE_KINDS = ["fleeting", "deposit", "idea"] as const;
export type NoteKind = (typeof NOTE_KINDS)[number];

/** The same limit as intent.ts's MAX_CONTENT; free text always shares one cap. */
export const NOTE_MAX_BODY = 20000;
export const NOTE_MAX_TITLE = 200;

/** Metadata-only row exposed by the Cockpit page contract. */
export interface NotebookIndexEntry {
  /** Vault-relative Markdown path, named for its display role in Cockpit. */
  name: string;
  ref: string;
  bytes?: number;
  mtime_ns?: number;
}

/** One raw note body, fetched only after an explicit selection. */
export interface NotebookReadResult {
  /** Vault-relative Markdown path. */
  file: string;
  content: string;
  ref: string;
  bytes?: number;
  returned_bytes?: number;
  truncated: boolean;
}

/**
 * A capture request.
 *
 * No `slug`/`path`/`filename` field, deliberately: the persisted filename is
 * always generated server-side from a timestamp, eliminating the whole class
 * of path-traversal risk a caller-supplied path would create. No field is
 * invented on the public side; the private-side validator is the last,
 * constructive check.
 */
export interface NoteCaptureRequest {
  note_kind: NoteKind;
  body: string;
  title?: string;
  /** Required for deposit: a reference such as
  `receipt://<id>` / `kanban://<board>/<task>`. */
  source_ref?: string;
  /**
   * Free provenance filled in by the panel from the current view, never
   * fabricated by the model — three weeks later you still know what you were
   * looking at.
   */
  context?: { view?: string; selection?: string };
}

export interface NoteCaptureResult {
  ok: true;
  note_kind: NoteKind;
  /** The path relative to the vault root, e.g. `inbox/<timestamp>-fleeting.md`. */
  relpath: string;
  bytes: number;
  /** Stable notebook reference shared by raw browsing and Notebook Hermes. */
  ref: string;
}

/** A deposit must have a source — a "conclusion" with no provenance becomes
 just another sourceless thought within weeks. */
export function noteCaptureRejection(request: NoteCaptureRequest): string | null {
  const body = request.body?.trim() ?? "";
  if (!body) return "正文不能为空";
  if (body.length > NOTE_MAX_BODY) return `正文最多 ${NOTE_MAX_BODY} 字`;
  if ((request.title?.length ?? 0) > NOTE_MAX_TITLE) return `标题最多 ${NOTE_MAX_TITLE} 字`;
  if (!NOTE_KINDS.includes(request.note_kind)) return "未知的 note_kind";
  if (request.note_kind === "deposit" && !request.source_ref?.trim()) {
    return "上浮结论必须带 source_ref(出处),否则三周后无从追溯";
  }
  return null;
}

/**
 * `notebook://<relpath>` is the stable identity shared by capture and the
 * Cockpit's founder-gated Notebook surface. Navigation never grants authority:
 * the server decides whether the body may be read or mutated; conversational
 * edits use Notebook Hermes → OC MCP, while direct human edits remain in Obsidian.
 */
export function notebookRef(relpath: string): string {
  return `notebook://${relpath.replace(/^\/+/, "")}`;
}
