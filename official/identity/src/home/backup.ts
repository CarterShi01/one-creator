import { createHash, randomBytes } from "node:crypto";
import {
  closeSync,
  constants,
  existsSync,
  fsyncSync,
  linkSync,
  lstatSync,
  openSync,
  readFileSync,
  unlinkSync,
  writeSync,
} from "node:fs";
import { dirname, isAbsolute, join } from "node:path";
import type { OfficialHomeState } from "./repository.js";
import { checksumOf, FileHomeRepository, loadHomeState, validateHomeState } from "./file-store.js";

export const HOME_BACKUP_SCHEMA = "contextoctopus.home-backup/1";

export interface HomeBackup {
  readonly schema: typeof HOME_BACKUP_SCHEMA;
  readonly created_at: string;
  readonly source_revision: number;
  readonly state: OfficialHomeState;
  readonly state_checksum: string;
  readonly backup_checksum: string;
}

function canonical(value: unknown): string {
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  const entries = Object.entries(value as Record<string, unknown>)
    .sort(([left], [right]) => left.localeCompare(right));
  return `{${entries.map(([key, item]) => `${JSON.stringify(key)}:${canonical(item)}`).join(",")}}`;
}

function digest(value: unknown): string {
  return createHash("sha256").update(canonical(value), "utf8").digest("hex");
}

function unsignedBackup(backup: Omit<HomeBackup, "backup_checksum">): Omit<HomeBackup, "backup_checksum"> {
  return backup;
}

export function createHomeBackup(
  repository: FileHomeRepository,
  clock: () => number = Date.now,
): HomeBackup {
  const current = repository.read();
  const { checksum: _discarded, ...unsignedState } = current;
  const state = validateHomeState({
    ...unsignedState,
    revision: current.revision + 1,
    sessions: [],
    nativeGrants: [],
    checksum: checksumOf({ ...unsignedState, revision: current.revision + 1, sessions: [], nativeGrants: [] }),
  });
  const createdAt = new Date(clock()).toISOString();
  if (!Number.isFinite(Date.parse(createdAt))) throw new Error("Home backup clock is invalid");
  const unsigned = unsignedBackup({
    schema: HOME_BACKUP_SCHEMA,
    created_at: createdAt,
    source_revision: current.revision,
    state,
    state_checksum: state.checksum,
  });
  return { ...unsigned, backup_checksum: digest(unsigned) };
}

export function verifyHomeBackup(document: unknown): HomeBackup {
  if (document == null || typeof document !== "object" || Array.isArray(document)) {
    throw new Error("Home backup must be an object");
  }
  const row = document as Record<string, unknown>;
  const fields = [
    "backup_checksum", "created_at", "schema", "source_revision", "state", "state_checksum",
  ];
  if (JSON.stringify(Object.keys(row).sort()) !== JSON.stringify(fields)
      || row.schema !== HOME_BACKUP_SCHEMA
      || typeof row.created_at !== "string" || !Number.isFinite(Date.parse(row.created_at))
      || !Number.isSafeInteger(row.source_revision) || Number(row.source_revision) < 0
      || typeof row.state_checksum !== "string" || !/^[a-f0-9]{64}$/.test(row.state_checksum)
      || typeof row.backup_checksum !== "string" || !/^[a-f0-9]{64}$/.test(row.backup_checksum)) {
    throw new Error("Home backup fields are invalid");
  }
  const rawState = row.state as Record<string, unknown> | null;
  const rawUnsigned = {
    schema: row.schema, created_at: row.created_at, source_revision: row.source_revision,
    state: row.state, state_checksum: row.state_checksum,
  };
  if (digest(rawUnsigned) !== row.backup_checksum || rawState?.checksum !== row.state_checksum) {
    throw new Error("Home backup checksum mismatch");
  }
  const state = loadHomeState(row.state).state;
  if (state.sessions.length !== 0 || state.nativeGrants.length !== 0
      || state.revision <= Number(row.source_revision)) {
    throw new Error("Home backup state is invalid");
  }
  const unsigned = {
    schema: row.schema,
    created_at: row.created_at,
    source_revision: row.source_revision,
    state,
    state_checksum: row.state_checksum,
  } as Omit<HomeBackup, "backup_checksum">;
  const normalized = { ...unsigned, state_checksum: state.checksum };
  return { ...normalized, backup_checksum: digest(normalized) };
}

function requirePrivateFile(path: string): void {
  if (!isAbsolute(path)) throw new Error("Home backup path must be absolute");
  const info = lstatSync(path);
  if (!info.isFile() || info.isSymbolicLink() || info.nlink !== 1
      || (process.platform !== "win32" && (info.mode & 0o777) !== 0o600)
      || info.size > 32 * 1024 * 1024) {
    throw new Error("Home backup must be a bounded mode-0600 regular file");
  }
}

function requirePrivateParent(path: string): void {
  const parent = dirname(path);
  const info = lstatSync(parent);
  if (!info.isDirectory() || info.isSymbolicLink()
      || (process.platform !== "win32" && (info.mode & 0o777) !== 0o700)) {
    throw new Error("Home backup parent must be a mode-0700 directory");
  }
}

export function writeHomeBackup(path: string, backup: HomeBackup): void {
  if (!isAbsolute(path) || existsSync(path)) throw new Error("Home backup output must be a new absolute path");
  requirePrivateParent(path);
  const temporary = join(dirname(path), `.home-backup-${process.pid}-${randomBytes(8).toString("hex")}`);
  let descriptor: number | null = null;
  try {
    descriptor = openSync(temporary, constants.O_CREAT | constants.O_EXCL | constants.O_WRONLY, 0o600);
    const bytes = Buffer.from(`${JSON.stringify(verifyHomeBackup(backup), null, 2)}\n`, "utf8");
    let offset = 0;
    while (offset < bytes.length) offset += writeSync(descriptor, bytes, offset, bytes.length - offset);
    fsyncSync(descriptor);
    closeSync(descriptor);
    descriptor = null;
    // Linking a complete fsynced inode publishes atomically and refuses replacement.
    linkSync(temporary, path);
    if (process.platform !== "win32") {
      const parent = openSync(dirname(path), constants.O_RDONLY);
      try { fsyncSync(parent); } finally { closeSync(parent); }
    }
  } finally {
    if (descriptor !== null) closeSync(descriptor);
    if (existsSync(temporary)) unlinkSync(temporary);
  }
  requirePrivateFile(path);
}

export function readHomeBackup(path: string): HomeBackup {
  requirePrivateFile(path);
  return verifyHomeBackup(JSON.parse(readFileSync(path, "utf8")) as unknown);
}

export function restoreHomeBackup(backup: HomeBackup, stateDirectory: string): OfficialHomeState {
  const verified = verifyHomeBackup(backup);
  const repository = new FileHomeRepository(stateDirectory);
  repository.restoreIntoEmpty(verified.state);
  return repository.read();
}
