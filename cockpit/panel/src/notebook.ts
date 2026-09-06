import type {
  NotebookIndexEntry,
  NotebookReadResult,
} from "../../contract/notebook.js";

type Row = Record<string, unknown>;

function row(value: unknown): Row | null {
  return value != null && typeof value === "object" && !Array.isArray(value)
    ? value as Row
    : null;
}

function text(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

/**
 * Translate Notebook Authority metadata into the browser-facing Cockpit
 * contract. The native OC App contract calls the relative filename `path`;
 * Cockpit historically calls the display field `name`. Keeping that
 * translation here prevents either frontend from depending on repository
 * vocabulary.
 */
export function notebookIndexEntries(value: unknown): NotebookIndexEntry[] {
  if (!Array.isArray(value)) return [];
  return value.flatMap((candidate) => {
    const source = row(candidate);
    if (!source) return [];
    const name = text(source.path) ?? text(source.name);
    if (!name) return [];
    const ref = text(source.ref) ?? `notebook://${name}`;
    return [{
      name,
      ref,
      ...(typeof source.bytes === "number" ? { bytes: source.bytes } : {}),
      ...(typeof source.mtime_ns === "number" ? { mtime_ns: source.mtime_ns } : {}),
    }];
  });
}

/** Translate one on-demand native `{path, body}` read into Cockpit's stable shape. */
export function notebookReadResult(value: unknown): NotebookReadResult | null {
  const source = row(value);
  if (!source || typeof source.error === "string") return null;
  const file = text(source.path) ?? text(source.file);
  const content = typeof source.body === "string"
    ? source.body
    : typeof source.content === "string" ? source.content : null;
  if (!file || content === null) return null;
  return {
    file,
    content,
    ref: text(source.ref) ?? `notebook://${file}`,
    ...(typeof source.bytes === "number" ? { bytes: source.bytes } : {}),
    ...(typeof source.returned_bytes === "number" ? { returned_bytes: source.returned_bytes } : {}),
    truncated: source.truncated === true,
  };
}

export interface NotebookCaptureAuthorityResult {
  readonly relpath: string;
  readonly ref: string;
  readonly bytes?: number;
}

/**
 * Accept the current native capture result (`path`, `ref`) and the former
 * tool result (`ok`, `relpath`) during the migration window. A false `ok`
 * remains a rejection; successful writes are never reported as failures just
 * because the authority renamed its fields.
 */
export function notebookCaptureResult(value: unknown): NotebookCaptureAuthorityResult | null {
  const source = row(value);
  if (!source || source.ok === false) return null;
  const relpath = text(source.path) ?? text(source.relpath);
  if (!relpath) return null;
  return {
    relpath,
    ref: text(source.ref) ?? `notebook://${relpath}`,
    ...(typeof source.bytes === "number" ? { bytes: source.bytes } : {}),
  };
}
