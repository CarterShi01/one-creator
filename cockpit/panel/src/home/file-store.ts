import { createHash, randomBytes } from "node:crypto";
import {
  closeSync,
  constants,
  existsSync,
  fsyncSync,
  lstatSync,
  mkdirSync,
  openSync,
  readFileSync,
  renameSync,
  statSync,
  unlinkSync,
  writeSync,
} from "node:fs";
import { dirname, isAbsolute, join } from "node:path";
import { HOME_STATE_SCHEMA } from "../../../contract/home.js";
import { COMPONENT_IDS, PLAN_IDS } from "./catalog.js";
import type {
  HomeRepository,
  MutableOfficialHomeState,
  OfficialHomeState,
} from "./repository.js";

function canonical(value: unknown): string {
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  const entries = Object.entries(value as Record<string, unknown>)
    .sort(([left], [right]) => left.localeCompare(right));
  return `{${entries.map(([key, item]) => `${JSON.stringify(key)}:${canonical(item)}`).join(",")}}`;
}

function checksumOf(state: Omit<OfficialHomeState, "checksum">): string {
  return createHash("sha256").update(canonical(state), "utf8").digest("hex");
}

function withChecksum(state: Omit<OfficialHomeState, "checksum">): OfficialHomeState {
  return { ...state, checksum: checksumOf(state) };
}

function initialState(): OfficialHomeState {
  return withChecksum({
    schema: HOME_STATE_SCHEMA,
    revision: 0,
    accounts: [],
    sessions: [],
    instances: [],
    checkouts: [],
  });
}

function requireString(value: unknown, label: string, max = 512): asserts value is string {
  if (typeof value !== "string" || !value || value.length > max) {
    throw new Error(`invalid Home state ${label}`);
  }
}

function requireTimestamp(value: unknown, label: string): asserts value is string {
  requireString(value, label, 64);
  if (!Number.isFinite(Date.parse(value))) throw new Error(`invalid Home state ${label}`);
}

function validate(document: unknown): OfficialHomeState {
  if (document == null || typeof document !== "object" || Array.isArray(document)) {
    throw new Error("invalid Home state document");
  }
  const row = document as Record<string, unknown>;
  const keys = Object.keys(row).sort();
  const expected = ["accounts", "checkouts", "checksum", "instances", "revision", "schema", "sessions"];
  if (JSON.stringify(keys) !== JSON.stringify(expected)
      || row.schema !== HOME_STATE_SCHEMA
      || !Number.isSafeInteger(row.revision) || Number(row.revision) < 0
      || !Array.isArray(row.accounts) || !Array.isArray(row.sessions)
      || !Array.isArray(row.instances) || !Array.isArray(row.checkouts)) {
    throw new Error("invalid Home state fields");
  }
  if (row.checkouts.length !== 0) throw new Error("unsupported Home checkout state");

  const accountIds = new Set<string>();
  const subjects = new Set<string>();
  const emails = new Set<string>();
  for (const account of row.accounts as Record<string, unknown>[]) {
    requireString(account.id, "account id", 96);
    requireString(account.issuer, "account issuer", 512);
    requireString(account.subject, "account subject", 256);
    requireString(account.email, "account email", 320);
    if (typeof account.displayName !== "string" || account.displayName.length > 80) {
      throw new Error("invalid Home state account display name");
    }
    requireTimestamp(account.createdAt, "account createdAt");
    requireTimestamp(account.updatedAt, "account updatedAt");
    const identity = `${account.issuer}\n${account.subject}`;
    if (accountIds.has(account.id) || subjects.has(identity) || emails.has(account.email)) {
      throw new Error("duplicate Home account identity");
    }
    accountIds.add(account.id);
    subjects.add(identity);
    emails.add(account.email);
  }

  const sessionDigests = new Set<string>();
  for (const session of row.sessions as Record<string, unknown>[]) {
    requireString(session.digest, "session digest", 64);
    requireString(session.accountId, "session account", 96);
    requireTimestamp(session.createdAt, "session createdAt");
    requireTimestamp(session.expiresAt, "session expiresAt");
    if (!/^[a-f0-9]{64}$/.test(session.digest) || !accountIds.has(session.accountId)
        || sessionDigests.has(session.digest)) {
      throw new Error("invalid Home session relation");
    }
    sessionDigests.add(session.digest);
  }

  const instanceIds = new Set<string>();
  for (const instance of row.instances as Record<string, unknown>[]) {
    requireString(instance.id, "instance id", 96);
    requireString(instance.ownerAccountId, "instance owner", 96);
    requireString(instance.name, "instance name", 80);
    requireString(instance.placement, "instance placement", 32);
    requireString(instance.status, "instance status", 32);
    requireString(instance.statusReason, "instance status reason", 160);
    requireString(instance.cockpitPath, "instance cockpit path", 512);
    requireString(instance.planId, "instance plan", 32);
    requireTimestamp(instance.createdAt, "instance createdAt");
    requireTimestamp(instance.updatedAt, "instance updatedAt");
    if (instance.lastSeenAt !== null) requireTimestamp(instance.lastSeenAt, "instance lastSeenAt");
    if (instance.version !== null && (typeof instance.version !== "string" || instance.version.length > 64)) {
      throw new Error("invalid Home instance version");
    }
    if (!accountIds.has(instance.ownerAccountId) || instanceIds.has(instance.id)
        || !new Set(["local", "recommended_cloud", "existing_server"]).has(instance.placement)
        || !new Set(["preparing", "waiting_for_claim", "ready", "offline", "needs_attention"]).has(instance.status)
        || !instance.cockpitPath.startsWith("/") || instance.cockpitPath.startsWith("//")
        || !PLAN_IDS.has(instance.planId as never)
        || !Array.isArray(instance.enabledComponents)
        || !instance.enabledComponents.every((item) => typeof item === "string" && COMPONENT_IDS.has(item as never))
        || !instance.enabledComponents.includes("core")
        || typeof instance.primary !== "boolean") {
      throw new Error("invalid Home instance relation");
    }
    instanceIds.add(instance.id);
  }

  requireString(row.checksum, "checksum", 64);
  const unsigned = {
    schema: row.schema,
    revision: row.revision,
    accounts: row.accounts,
    sessions: row.sessions,
    instances: row.instances,
    checkouts: row.checkouts,
  } as unknown as Omit<OfficialHomeState, "checksum">;
  if (!/^[a-f0-9]{64}$/.test(row.checksum) || checksumOf(unsigned) !== row.checksum) {
    throw new Error("Home state checksum mismatch");
  }
  return row as unknown as OfficialHomeState;
}

function ensurePrivateDirectory(directory: string): void {
  if (!isAbsolute(directory) || directory === "/") throw new Error("OC_HOME_STATE_DIR must be an absolute private directory");
  if (!existsSync(directory)) mkdirSync(directory, { recursive: true, mode: 0o700 });
  const info = lstatSync(directory);
  if (!info.isDirectory() || info.isSymbolicLink() || (info.mode & 0o777) !== 0o700) {
    throw new Error("OC_HOME_STATE_DIR must be a real mode-0700 directory");
  }
}

function ensurePrivateFile(path: string): void {
  const info = lstatSync(path);
  if (!info.isFile() || info.isSymbolicLink() || (info.mode & 0o777) !== 0o600) {
    throw new Error("Home state must be a real mode-0600 file");
  }
}

export class FileHomeRepository implements HomeRepository {
  readonly path: string;
  private state: OfficialHomeState;

  constructor(directory: string) {
    ensurePrivateDirectory(directory);
    this.path = join(directory, "home-state.json");
    if (!existsSync(this.path)) this.write(initialState());
    ensurePrivateFile(this.path);
    this.state = validate(JSON.parse(readFileSync(this.path, "utf8")) as unknown);
  }

  read(): OfficialHomeState {
    return structuredClone(this.state);
  }

  update<Result>(mutation: (state: MutableOfficialHomeState) => Result): Result {
    const unsigned = structuredClone(this.state) as unknown as { checksum?: string };
    delete unsigned.checksum;
    const draft = unsigned as unknown as MutableOfficialHomeState;
    const result = mutation(draft);
    draft.revision += 1;
    const next = validate(withChecksum(draft));
    this.write(next);
    this.state = next;
    return result;
  }

  private write(state: OfficialHomeState): void {
    const directoryPath = dirname(this.path);
    const temporary = join(directoryPath, `.home-state-${process.pid}-${randomBytes(8).toString("hex")}`);
    let descriptor: number | null = null;
    try {
      descriptor = openSync(temporary, constants.O_CREAT | constants.O_EXCL | constants.O_WRONLY, 0o600);
      const bytes = Buffer.from(`${JSON.stringify(state, null, 2)}\n`, "utf8");
      let offset = 0;
      while (offset < bytes.length) {
        offset += writeSync(descriptor, bytes, offset, bytes.length - offset);
      }
      fsyncSync(descriptor);
      closeSync(descriptor);
      descriptor = null;
      renameSync(temporary, this.path);
      const directory = openSync(directoryPath, constants.O_RDONLY);
      try { fsyncSync(directory); } finally { closeSync(directory); }
    } finally {
      if (descriptor !== null) closeSync(descriptor);
      if (existsSync(temporary)) unlinkSync(temporary);
    }
    ensurePrivateFile(this.path);
    if (statSync(this.path).size > 16 * 1024 * 1024) throw new Error("Home state exceeds bounded size");
  }
}

export { checksumOf, validate as validateHomeState };

