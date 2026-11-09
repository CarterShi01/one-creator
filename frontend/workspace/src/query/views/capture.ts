/**
 * Public-side acceptance of capturing a thought or surfacing a conclusion.
 *
 * The public side writes a proposal; the private-side constructive
 * validator is the authority. This layer only fails fast, plus one thing
 * the private side cannot do: turning a principal into a landing location
 * and an attribution, since the private side cannot see which team member
 * called the public surface.
 */

import {
  NOTE_KINDS,
  noteCaptureRejection,
  type NoteCaptureRequest,
  type NoteKind,
} from "@oc/contract/notebook";
/** Only the principal id is read: it becomes the capture attribution. */
export interface CapturePrincipal { readonly id: string }

export interface AcceptedCapture {
  note_kind: NoteKind;
  body: string;
  title: string | null;
  source_ref: string | null;
  context: { view?: string; selection?: string } | null;
  /**
   * The private-side landing path prefix, decided by the principal, never
   * accepting any path input from the request body — together with the
   * server always generating the filename, this eliminates the whole
   * path-traversal class of bug at the entry point.
   */
  inbox_scope: string;
  author: string;
}

function trimmed(value: unknown, max: number): string | null {
  if (typeof value !== "string") return null;
  const text = value.trim();
  if (!text) return null;
  return text.slice(0, max);
}

export function acceptCapture(
  body: unknown,
  principal: CapturePrincipal,
): { ok: true; value: AcceptedCapture } | { ok: false; reason: string } {
  if (!body || typeof body !== "object" || Array.isArray(body)) {
    return { ok: false, reason: "请求体必须是对象" };
  }
  const raw = body as Record<string, unknown>;

  const noteKind = raw.note_kind;
  if (typeof noteKind !== "string" || !NOTE_KINDS.includes(noteKind as NoteKind)) {
    return { ok: false, reason: `note_kind 必须是 ${NOTE_KINDS.join(" / ")}` };
  }

  const request: NoteCaptureRequest = {
    note_kind: noteKind as NoteKind,
    body: typeof raw.body === "string" ? raw.body : "",
    title: trimmed(raw.title, 200) ?? undefined,
    source_ref: trimmed(raw.source_ref, 256) ?? undefined,
  } as NoteCaptureRequest;
  const rejection = noteCaptureRejection(request);
  if (rejection) return { ok: false, reason: rejection };

  const context = raw.context;
  const parsedContext =
    context && typeof context === "object" && !Array.isArray(context)
      ? {
          view: trimmed((context as Record<string, unknown>).view, 40) ?? undefined,
          selection: trimmed((context as Record<string, unknown>).selection, 200) ?? undefined,
        }
      : null;

  return {
    ok: true,
    value: {
      note_kind: request.note_kind,
      body: request.body.trim(),
      title: request.title ?? null,
      source_ref: request.source_ref ?? null,
      context: parsedContext as AcceptedCapture["context"],
      // Notebook is tenant-scoped by OC App. Attribution remains explicit;
      // the browser never chooses a datastore or security scope.
      inbox_scope: "",
      author: principal.id,
    },
  };
}

/**
 * The private-side tool call. No slug/path/filename field — the persisted
 * filename is generated from a timestamp on the private side. Any extra
 * field the public side sends never gets through the private side's
 * constructive allowlist; omitting it here just avoids the illusion that
 * it would be honored.
 */
export function captureToolCall(value: AcceptedCapture): {
  tool: string;
  args: Record<string, unknown>;
} {
  return {
    tool: "notebook_capture",
    args: {
      note_kind: value.note_kind,
      body: value.body,
      title: value.title,
      source_ref: value.source_ref,
      author: value.author,
      inbox_scope: value.inbox_scope,
      origin: "cockpit",
      context_view: value.context?.view ?? null,
      context_selection: value.context?.selection ?? null,
    },
  };
}
