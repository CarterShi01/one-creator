import { createHash } from "node:crypto";
import { TextDecoder } from "node:util";
import { fromBuffer, type Entry, type ZipFile } from "yauzl";
import { SHARING_LIMITS, type SharePackageFile, type SharePackagePreview } from "../../contract/sharing.js";
import { SharingError } from "./errors.js";

const MANIFEST = ".oc/resource-package.json";
const MAX_FILES = 2000;
const MAX_MANIFEST = 1024 * 1024;
const MAX_EXPANDED = 32 * 1024 * 1024;
const utf8 = new TextDecoder("utf-8", { fatal: true });

function invalid(): SharingError {
  return new SharingError(422, "share_preview_invalid_package", "The shared resource package cannot be safely previewed.");
}

function object(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function fields(value: Record<string, unknown>, expected: readonly string[]): boolean {
  return JSON.stringify(Object.keys(value).sort()) === JSON.stringify([...expected].sort());
}

function text(value: unknown, maximum: number, nonempty = false): value is string {
  return typeof value === "string" && value.length <= maximum && (!nonempty || value.length > 0)
    && !/[\uD800-\uDFFF]/u.test(value);
}

function portablePath(value: unknown): value is string {
  return text(value, 1024, true) && value === value.normalize("NFC")
    && !/[\x00-\x1f<>:"|?*\\]/.test(value)
    && value.split("/").every((part) => part !== "" && part !== "." && part !== ".."
      && !/[ .]$/.test(part) && !/^(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)/i.test(part))
    && value.split("/")[0]!.toLowerCase() !== ".oc";
}

function decode(bytes: Buffer): string {
  try { return utf8.decode(bytes); } catch { throw invalid(); }
}

function manifestJson(bytes: Buffer): unknown {
  const source = decode(bytes);
  let value: unknown;
  try { value = JSON.parse(source) as unknown; } catch { throw invalid(); }
  // JSON.parse alone loses duplicate keys. Keep its grammar validation and
  // separately walk tokens so the viewer cannot reinterpret an import manifest.
  const tokens = source.match(/"(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null|[{}[\]:,]/g) ?? [];
  let index = 0;
  function visit(depth: number): void {
    if (depth > 64) throw invalid();
    const token = tokens[index++];
    if (token === "{") {
      const keys = new Set<string>();
      while (tokens[index] !== "}") {
        const key: unknown = JSON.parse(tokens[index++]!);
        if (typeof key !== "string" || !text(key, MAX_MANIFEST) || keys.has(key) || tokens[index++] !== ":") throw invalid();
        keys.add(key);
        visit(depth + 1);
        if (tokens[index] === ",") index++;
        else break;
      }
      if (tokens[index++] !== "}") throw invalid();
    } else if (token === "[") {
      while (tokens[index] !== "]") {
        visit(depth + 1);
        if (tokens[index] === ",") index++;
        else break;
      }
      if (tokens[index++] !== "]") throw invalid();
    } else if (token?.startsWith('"')) {
      if (!text(JSON.parse(token) as unknown, MAX_MANIFEST)) throw invalid();
    } else if (token === undefined || !["true", "false", "null"].includes(token) && !Number.isFinite(Number(token))) {
      throw invalid();
    }
  }
  visit(0);
  if (index !== tokens.length) throw invalid();
  return value;
}

async function openZip(bytes: Buffer): Promise<ZipFile> {
  return new Promise((resolve, reject) => {
    fromBuffer(bytes, { lazyEntries: true, autoClose: false, decodeStrings: false, validateEntrySizes: true }, (error, zip) => {
      if (error || !zip) reject(invalid());
      else resolve(zip);
    });
  });
}

async function entries(zip: ZipFile): Promise<Map<string, Entry>> {
  return new Promise((resolve, reject) => {
    const result = new Map<string, Entry>();
    const folded = new Set<string>();
    let total = 0;
    const fail = () => { zip.close(); reject(invalid()); };
    zip.once("error", fail);
    zip.on("entry", (entry: Entry) => {
      const rawName: unknown = entry.fileName;
      let path: string;
      try {
        if (!Buffer.isBuffer(rawName)) throw invalid();
        path = decode(rawName);
      } catch { fail(); return; }
      const mode = entry.externalFileAttributes >>> 16 & 0xf000;
      total += entry.uncompressedSize;
      if ((path !== MANIFEST && !portablePath(path)) || folded.has(path.toLowerCase())
          || !Number.isSafeInteger(entry.uncompressedSize) || entry.uncompressedSize < 0
          || entry.uncompressedSize > (path === MANIFEST ? MAX_MANIFEST : SHARING_LIMITS.package_max_bytes)
          || total > MAX_EXPANDED + MAX_MANIFEST || result.size >= MAX_FILES + 1
          || (mode !== 0 && mode !== 0x8000) || entry.isEncrypted()
          || ![0, 8].includes(entry.compressionMethod)) { fail(); return; }
      folded.add(path.toLowerCase());
      result.set(path, entry);
      zip.readEntry();
    });
    zip.once("end", () => { zip.removeListener("error", fail); resolve(result); });
    zip.readEntry();
  });
}

async function content(zip: ZipFile, entry: Entry, collect: boolean): Promise<{ bytes: Buffer; digest: string }> {
  return new Promise((resolve, reject) => {
    const fail = () => { zip.removeListener("error", fail); reject(invalid()); };
    zip.once("error", fail);
    zip.openReadStream(entry, (error, stream) => {
      if (error || !stream) { fail(); return; }
      let length = 0;
      const chunks: Buffer[] = [];
      const hash = createHash("sha256");
      stream.on("data", (chunk: Buffer) => {
        length += chunk.length;
        if (length > entry.uncompressedSize) { stream.destroy(invalid()); return; }
        hash.update(chunk);
        if (collect) chunks.push(chunk);
      });
      stream.once("error", fail);
      stream.once("end", () => {
        zip.removeListener("error", fail);
        if (length !== entry.uncompressedSize) reject(invalid());
        else resolve({ bytes: Buffer.concat(chunks), digest: hash.digest("hex") });
      });
    });
  });
}

export async function resourcePreview(bytes: Buffer, requestedPath: string | null): Promise<SharePackagePreview> {
  if (bytes.length > SHARING_LIMITS.package_max_bytes || requestedPath !== null && !portablePath(requestedPath)) throw invalid();
  const zip = await openZip(bytes);
  let zipFailed = false;
  zip.on("error", () => { zipFailed = true; });
  try {
    const archive = await entries(zip);
    const manifestEntry = archive.get(MANIFEST);
    if (!manifestEntry) throw invalid();
    const manifest = manifestJson((await content(zip, manifestEntry, true)).bytes);
    if (!object(manifest) || !fields(manifest, [
      "schema", "kind", "source", "metadata", "created_at", "files", "dependencies", "excluded",
    ]) || manifest.schema !== "oc.resource-package/1"
        || manifest.kind !== "project" && manifest.kind !== "team"
        || !object(manifest.source) || !fields(manifest.source, ["ref", "title", "revision"])
        || !text(manifest.source.ref, 1000, true) || !text(manifest.source.title, 1000, true)
        || !text(manifest.source.revision, 1000, true) || !object(manifest.metadata)
        || !text(manifest.created_at, 1000)
        || !Array.isArray(manifest.files) || manifest.files.length > MAX_FILES
        || manifest.files.length !== archive.size - 1
        || !Array.isArray(manifest.dependencies) || manifest.dependencies.length > 256
        || !Array.isArray(manifest.excluded) || manifest.excluded.length > MAX_FILES
        || manifest.excluded.some((path) => !text(path, 1024))) throw invalid();
    const dependencies: SharePackagePreview["dependencies"][number][] = [];
    const refs = new Set<string>();
    for (const dependency of manifest.dependencies) {
      if (!object(dependency) || !fields(dependency, ["ref", "version", "required"])
          || !text(dependency.ref, 500, true) || refs.has(dependency.ref)
          || dependency.version !== null && !text(dependency.version, MAX_MANIFEST)
          || typeof dependency.required !== "boolean") throw invalid();
      refs.add(dependency.ref);
      dependencies.push({ ref: dependency.ref, version: dependency.version, required: dependency.required });
    }
    const files: SharePackageFile[] = [];
    const seen = new Set<string>();
    let total = 0;
    for (const file of manifest.files) {
      if (!object(file) || !fields(file, ["path", "size", "sha256", "media_type"])
          || !portablePath(file.path) || seen.has(file.path) || !archive.has(file.path)
          || !Number.isSafeInteger(file.size) || file.size !== archive.get(file.path)!.uncompressedSize
          || !text(file.sha256, 64) || !/^[a-f0-9]{64}$/.test(file.sha256)
          || !text(file.media_type, 200)) throw invalid();
      seen.add(file.path);
      total += Number(file.size);
      files.push({ path: file.path, size: Number(file.size), sha256: file.sha256, media_type: file.media_type });
    }
    if (total > MAX_EXPANDED) throw invalid();
    if (requestedPath !== null && !seen.has(requestedPath)) {
      throw new SharingError(404, "share_file_not_found", "This path is not a file in the shared snapshot.");
    }
    const selected = requestedPath ?? files.find((file) => file.size <= SHARING_LIMITS.preview_max_text_bytes)?.path ?? files[0]?.path;
    let file: SharePackagePreview["file"] = null;
    for (const descriptor of files) {
      if (zipFailed) throw invalid();
      const collect = descriptor.path === selected && descriptor.size <= SHARING_LIMITS.preview_max_text_bytes;
      const result = await content(zip, archive.get(descriptor.path)!, collect);
      if (result.digest !== descriptor.sha256) throw invalid();
      if (descriptor.path === selected) {
        let body: string | null = null;
        if (collect && !result.bytes.includes(0)) {
          try { body = utf8.decode(result.bytes); } catch { body = null; }
        }
        file = {
          path: descriptor.path, text: body,
          state: !collect ? "too_large" : body === null ? "binary" : "text",
        };
      }
    }
    if (zipFailed) throw invalid();
    return {
      kind: manifest.kind, source: {
        ref: manifest.source.ref, title: manifest.source.title, revision: manifest.source.revision,
      },
      created_at: manifest.created_at, files, dependencies, file,
    };
  } finally { zip.close(); }
}
