import {
  createCipheriv, createDecipheriv, createHash, hkdfSync, randomBytes,
} from "node:crypto";
import {
  closeSync, constants, existsSync, fstatSync, fsyncSync, lstatSync, mkdirSync,
  openSync, readFileSync, readdirSync, renameSync, unlinkSync, writeFileSync, writeSync,
} from "node:fs";
import { dirname, isAbsolute, join, parse, resolve } from "node:path";
import { SHARING_LIMITS } from "../../contract/sharing.js";
import { DEFAULT_SHARING_BUDGETS, sharingMasterKey, type SharingBudgets } from "./config.js";
import { SharingError, sharingStorageError } from "./errors.js";
import {
  SHARING_STATE_SCHEMA,
  SHARING_NONCES_MAX,
  SHARING_TERMINAL_RETENTION_DAYS,
  shareTerminalAt,
  type MutableSharingState,
  type SharingPackages,
  type SharingRepository,
  type SharingState,
  type WritableSharingPackages,
} from "./repository.js";

const STATE_MAX_BYTES = 64 * 1024 * 1024;
const ENCRYPTED_SCHEMA = "oc.sharing-encrypted/1";
const SHARE_ID = /^share_[A-Za-z0-9_-]{24}$/;
const DIGEST = /^[a-f0-9]{64}$/;
const ITEM_FIELDS = [
  "id", "sender_account_id", "source_instance_id", "recipients", "subject", "body",
  "package_digest", "package_size", "created_at", "expires_at", "revoked_at",
  "draft_id", "draft_revision", "intent_id",
].sort();
const waitCell = new Int32Array(new SharedArrayBuffer(4));

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function fields(value: Record<string, unknown>, expected: readonly string[]): boolean {
  return JSON.stringify(Object.keys(value).sort()) === JSON.stringify([...expected].sort());
}

function text(value: unknown, max = 1024): value is string {
  return typeof value === "string" && value.length <= max;
}

function date(value: unknown): value is string {
  return text(value, 64) && Number.isFinite(Date.parse(value));
}

function validateState(value: unknown): SharingState {
  if (!record(value) || !fields(value, ["schema", "revision", "shares", "nonces"])
      || value.schema !== SHARING_STATE_SCHEMA
      || !Number.isSafeInteger(value.revision) || Number(value.revision) < 0
      || !Array.isArray(value.shares) || !Array.isArray(value.nonces)
      || value.nonces.length > SHARING_NONCES_MAX) throw sharingStorageError();
  const ids = new Set<string>();
  const intents = new Set<string>();
  for (const share of value.shares) {
    if (!record(share) || !fields(share, ["item", "content_digest"])
        || !text(share.content_digest, 64) || !DIGEST.test(share.content_digest)
        || !record(share.item) || !fields(share.item, ITEM_FIELDS)) throw sharingStorageError();
    const item = share.item;
    if (!text(item.id) || !SHARE_ID.test(item.id) || ids.has(item.id)
        || !text(item.sender_account_id, 256) || !item.sender_account_id
        || !text(item.source_instance_id, 128) || !item.source_instance_id
        || !Array.isArray(item.recipients) || item.recipients.length < 1
        || item.recipients.length > SHARING_LIMITS.recipients_max
        || item.recipients.some((id) => !text(id, 256) || !id)
        || new Set(item.recipients).size !== item.recipients.length
        || !text(item.subject) || [...item.subject].length > SHARING_LIMITS.subject_max_chars
        || !text(item.body, SHARING_LIMITS.body_max_bytes)
        || Buffer.byteLength(item.body, "utf8") > SHARING_LIMITS.body_max_bytes
        || !text(item.package_digest, 64) || !DIGEST.test(item.package_digest)
        || !Number.isSafeInteger(item.package_size) || Number(item.package_size) < 0
        || Number(item.package_size) > SHARING_LIMITS.package_max_bytes
        || !date(item.created_at) || !date(item.expires_at)
        || (item.revoked_at !== null && !date(item.revoked_at))
        || !text(item.draft_id, 256) || !item.draft_id
        || !Number.isSafeInteger(item.draft_revision) || Number(item.draft_revision) < 1
        || !text(item.intent_id, 256) || !item.intent_id) throw sharingStorageError();
    const key = JSON.stringify([item.sender_account_id, item.intent_id]);
    if (intents.has(key)) throw sharingStorageError();
    ids.add(item.id);
    intents.add(key);
  }
  const nonces = new Set<string>();
  for (const nonce of value.nonces) {
    if (!record(nonce) || !fields(nonce, ["digest", "expires_at"])
        || !text(nonce.digest, 64) || !DIGEST.test(nonce.digest) || nonces.has(nonce.digest)
        || !Number.isSafeInteger(nonce.expires_at) || Number(nonce.expires_at) < 0) {
      throw sharingStorageError();
    }
    nonces.add(nonce.digest);
  }
  return value as unknown as SharingState;
}

function privateDirectory(path: string, initialize = true): void {
  if (!isAbsolute(path) || resolve(path) === parse(resolve(path)).root) {
    throw new Error("OC_SHARING_STATE_DIR must be an absolute private directory");
  }
  if (!existsSync(path) && initialize) mkdirSync(path, { recursive: true, mode: 0o700 });
  const info = lstatSync(path);
  if (!info.isDirectory() || info.isSymbolicLink()
      || (process.platform !== "win32" && (info.mode & 0o777) !== 0o700)) {
    throw new Error("Sharing storage requires real mode-0700 directories (private NTFS ACLs on Windows)");
  }
}

function privateFile(path: string, maxBytes: number) {
  const info = lstatSync(path);
  if (!info.isFile() || info.isSymbolicLink() || info.nlink !== 1 || info.size > maxBytes
      || (process.platform !== "win32" && (info.mode & 0o777) !== 0o600)) {
    throw sharingStorageError();
  }
  return info;
}

function readPrivate(path: string, maxBytes: number): Buffer {
  const info = privateFile(path, maxBytes);
  const fd = openSync(path, constants.O_RDONLY | (constants.O_NOFOLLOW ?? 0));
  try {
    const opened = fstatSync(fd);
    if (opened.ino !== info.ino || opened.dev !== info.dev || opened.size > maxBytes) {
      throw sharingStorageError();
    }
    return readFileSync(fd);
  } finally { closeSync(fd); }
}

function syncDirectory(directory: string): void {
  if (process.platform === "win32") return;
  const fd = openSync(directory, constants.O_RDONLY);
  try { fsyncSync(fd); } finally { closeSync(fd); }
}

function atomicWrite(path: string, bytes: Buffer): void {
  const directory = dirname(path);
  const staging = join(directory, `.sharing-write-${process.pid}-${randomBytes(12).toString("hex")}`);
  let fd: number | null = null;
  try {
    fd = openSync(staging, constants.O_CREAT | constants.O_EXCL | constants.O_WRONLY, 0o600);
    let offset = 0;
    while (offset < bytes.length) offset += writeSync(fd, bytes, offset, bytes.length - offset);
    fsyncSync(fd);
    closeSync(fd);
    fd = null;
    renameSync(staging, path);
    syncDirectory(directory);
  } finally {
    if (fd !== null) closeSync(fd);
    if (existsSync(staging)) unlinkSync(staging);
  }
}

function encryptedMax(plainMax: number): number {
  return Math.ceil(plainMax / 3) * 4 + 1024;
}

function decode(value: unknown, maxBytes: number): Buffer {
  if (typeof value !== "string" || value.length > Math.ceil(maxBytes / 3) * 4) {
    throw sharingStorageError();
  }
  const bytes = Buffer.from(value, "base64");
  if (bytes.length > maxBytes || bytes.toString("base64") !== value) throw sharingStorageError();
  return bytes;
}

export class FileSharingRepository implements SharingRepository {
  readonly path: string;
  readonly packagesDirectory: string;
  private readonly lockPath: string;
  private readonly recoveryPath: string;
  private readonly stateKey: Buffer;
  private readonly packageKey: Buffer;
  private readonly budgets: SharingBudgets;
  private readonly clock: () => number;

  constructor(directory: string, masterKeyBase64: string, options: {
    readonly budgets?: SharingBudgets;
    readonly clock?: () => number;
    readonly initialize?: boolean;
    readonly recoverUncommitted?: boolean;
  } = {}) {
    this.budgets = { ...(options.budgets ?? DEFAULT_SHARING_BUDGETS) };
    this.clock = options.clock ?? Date.now;
    if ([this.budgets.totalBytes, this.budgets.senderBytes, this.budgets.senderItems]
      .some((value) => !Number.isSafeInteger(value) || value < 1)) {
      throw new Error("Sharing budgets must be positive safe integers");
    }
    const masterKey = sharingMasterKey(masterKeyBase64);
    this.stateKey = Buffer.from(hkdfSync("sha256", masterKey, "oc.sharing/1", "state", 32));
    this.packageKey = Buffer.from(hkdfSync("sha256", masterKey, "oc.sharing/1", "package", 32));
    privateDirectory(directory, options.initialize);
    this.path = join(directory, "sharing-state.enc");
    this.packagesDirectory = join(directory, "packages");
    privateDirectory(this.packagesDirectory, options.initialize);
    this.lockPath = join(directory, ".sharing-state.lock");
    this.recoveryPath = join(directory, ".sharing-lock-recovery");
    this.withLock(() => {
      if (!existsSync(this.path)) {
        if (options.initialize === false) throw sharingStorageError();
        if (readdirSync(this.packagesDirectory).some((file) => /^share_[A-Za-z0-9_-]{24}\.enc$/.test(file))) {
          throw sharingStorageError();
        }
        this.save({ schema: SHARING_STATE_SCHEMA, revision: 0, shares: [], nonces: [] });
      }
      const state = this.load();
      if (options.recoverUncommitted === false) return;
      const referenced = new Set(state.shares.map((share) => `${share.item.id}.enc`));
      for (const file of readdirSync(this.packagesDirectory)) {
        if (/^share_[A-Za-z0-9_-]{24}\.enc$/.test(file) && !referenced.has(file)) {
          unlinkSync(join(this.packagesDirectory, file));
        }
      }
      for (const storageDirectory of [directory, this.packagesDirectory]) {
        for (const file of readdirSync(storageDirectory)) {
          if (/^\.sharing-write-[0-9]+-[a-f0-9]{24}$/.test(file)) unlinkSync(join(storageDirectory, file));
        }
      }
    });
  }

  inspect<Result>(reader: (state: SharingState, packages: SharingPackages) => Result): Result {
    return this.withLock(() => reader(this.load(), { read: (id) => this.readPackage(id) }));
  }

  update<Result>(
    mutation: (state: MutableSharingState, packages: WritableSharingPackages) => Result,
  ): Result {
    return this.withLock(() => {
      const state = structuredClone(this.load()) as MutableSharingState;
      const before = JSON.stringify(state);
      // Envelopes that stopped being downloadable long ago leave with the
      // next write: no daemon, and the mutation never sees them.
      const now = this.clock();
      const horizon = now - SHARING_TERMINAL_RETENTION_DAYS * 24 * 3600 * 1000;
      const pruned = state.shares.filter((share) => {
        const terminalAt = shareTerminalAt(share.item, now);
        return terminalAt !== null && terminalAt <= horizon;
      }).map((share) => share.item.id);
      if (pruned.length > 0) {
        const gone = new Set(pruned);
        state.shares = state.shares.filter((share) => !gone.has(share.item.id));
      }
      const pending = new Map<string, Buffer>();
      const result = mutation(state, {
        read: (id) => this.readPackage(id),
        write: (id, value) => {
          if (!SHARE_ID.test(id) || value.length > SHARING_LIMITS.package_max_bytes
              || pending.has(id) || existsSync(this.packagePath(id))) throw sharingStorageError();
          pending.set(id, Buffer.from(value));
        },
      });
      if (pending.size === 0 && JSON.stringify(state) === before) return result;
      state.revision += 1;
      validateState(state);
      const encryptedState = this.sealState(state);
      const encryptedPackages = new Map([...pending].map(([id, bytes]) => [
        id, this.seal(bytes, this.packageKey, `package\n${id}`),
      ]));
      this.enforceBudgets(state, encryptedState.length, encryptedPackages);
      for (const [id, bytes] of encryptedPackages) {
        atomicWrite(this.packagePath(id), bytes);
      }
      // The state rename is the commit point. A crash before it leaves only
      // encrypted, unreferenced packages, removed under the next startup lock.
      atomicWrite(this.path, encryptedState);
      // After the commit point a pruned share's package is unreferenced; a
      // crash here leaves it for the same startup sweep as any other orphan.
      let removed = false;
      for (const id of pruned) {
        if (pending.has(id)) continue;
        try { unlinkSync(this.packagePath(id)); removed = true; }
        catch (error) { if ((error as NodeJS.ErrnoException).code !== "ENOENT") throw error; }
      }
      if (removed) syncDirectory(this.packagesDirectory);
      return result;
    });
  }

  private packageSizes(): Map<string, number> {
    const sizes = new Map<string, number>();
    for (const file of readdirSync(this.packagesDirectory)) {
      if (!/^share_[A-Za-z0-9_-]{24}\.enc$/.test(file)) continue;
      sizes.set(file.slice(0, -4), privateFile(
        join(this.packagesDirectory, file), encryptedMax(SHARING_LIMITS.package_max_bytes),
      ).size);
    }
    return sizes;
  }

  private enforceBudgets(state: SharingState, stateSize: number, pending: ReadonlyMap<string, Buffer>): void {
    const sizes = this.packageSizes();
    const packageBytes = [...sizes.values()].reduce((sum, size) => sum + size, 0);
    const current = privateFile(this.path, encryptedMax(STATE_MAX_BYTES)).size + packageBytes;
    const total = stateSize + packageBytes
      + [...pending.values()].reduce((sum, bytes) => sum + bytes.length, 0);
    const controlReserve = Math.min(32 * 1024 ** 2, Math.floor(this.budgets.totalBytes / 10));
    const limit = this.budgets.totalBytes - (pending.size > 0 ? controlReserve : 0);
    if (total > limit && (pending.size > 0 || total > current)) {
      throw new SharingError(413, "sharing_total_storage_exceeded", "Official sharing storage budget is full; no new share was accepted.");
    }
    const senders = new Set(state.shares.filter((share) => pending.has(share.item.id))
      .map((share) => share.item.sender_account_id));
    for (const sender of senders) {
      const shares = state.shares.filter((share) => share.item.sender_account_id === sender);
      // Only shares that can still be downloaded hold a slot: a revoked or
      // expired one must never stop this Account from sending again.
      const now = this.clock();
      if (shares.filter((share) => shareTerminalAt(share.item, now) === null).length > this.budgets.senderItems) {
        throw new SharingError(413, "sharing_sender_items_exceeded", "This sender Account reached its live sharing item budget; revoke a share or wait for one to expire.");
      }
      const bytes = shares.reduce((sum, share) => {
        // Reserve the eventual revoke timestamp, not another share or package.
        const charged = { ...share, item: { ...share.item, revoked_at: share.item.revoked_at ?? "+275760-09-13T00:00:00.000Z" } };
        return sum + Math.ceil(Buffer.byteLength(JSON.stringify(charged), "utf8") / 3) * 4
          + (pending.get(share.item.id)?.length ?? sizes.get(share.item.id) ?? 0);
      }, 0);
      if (bytes > this.budgets.senderBytes) {
        throw new SharingError(413, "sharing_sender_storage_exceeded", "This sender Account reached its sharing byte budget.");
      }
    }
  }

  maintainPackages(confirm = false, now = Date.now()): {
    readonly mode: "dry-run" | "confirm";
    readonly candidates: readonly { readonly share_id: string; readonly reason: "expired" | "revoked"; readonly bytes: number }[];
    readonly reclaimable_bytes: number;
    readonly removed_bytes: number;
    readonly removed_count: number;
    readonly already_missing_count: number;
  } {
    if (!Number.isSafeInteger(now) || now < 0) throw new Error("Invalid sharing maintenance time");
    return this.withLock(() => {
      const state = this.load();
      const candidates: { share_id: string; reason: "expired" | "revoked"; bytes: number }[] = [];
      let alreadyMissing = 0;
      for (const { item } of state.shares) {
        if (item.revoked_at === null && Date.parse(item.expires_at) > now) continue;
        try { privateFile(this.packagePath(item.id), encryptedMax(SHARING_LIMITS.package_max_bytes)); }
        catch (error) {
          if ((error as NodeJS.ErrnoException).code === "ENOENT") { alreadyMissing += 1; continue; }
          throw error;
        }
        const bytes = this.readPackage(item.id);
        if (bytes.length !== item.package_size
            || createHash("sha256").update(bytes).digest("hex") !== item.package_digest) throw sharingStorageError();
        candidates.push({
          share_id: item.id, reason: item.revoked_at !== null ? "revoked" : "expired",
          bytes: privateFile(this.packagePath(item.id), encryptedMax(SHARING_LIMITS.package_max_bytes)).size,
        });
      }
      if (confirm) {
        for (const candidate of candidates) unlinkSync(this.packagePath(candidate.share_id));
        if (candidates.length > 0) syncDirectory(this.packagesDirectory);
      }
      const reclaimable = candidates.reduce((sum, candidate) => sum + candidate.bytes, 0);
      return {
        mode: confirm ? "confirm" : "dry-run", candidates, reclaimable_bytes: reclaimable,
        removed_bytes: confirm ? reclaimable : 0, removed_count: confirm ? candidates.length : 0,
        already_missing_count: alreadyMissing,
      };
    });
  }

  private packagePath(id: string): string {
    if (!SHARE_ID.test(id)) throw sharingStorageError();
    return join(this.packagesDirectory, `${id}.enc`);
  }

  private readPackage(id: string): Buffer {
    try {
      return this.unseal(
        readPrivate(this.packagePath(id), encryptedMax(SHARING_LIMITS.package_max_bytes)),
        this.packageKey, `package\n${id}`, SHARING_LIMITS.package_max_bytes,
      );
    } catch { throw sharingStorageError(); }
  }

  private seal(bytes: Buffer, key: Buffer, context: string): Buffer {
    const iv = randomBytes(12);
    const cipher = createCipheriv("aes-256-gcm", key, iv);
    cipher.setAAD(Buffer.from(`${ENCRYPTED_SCHEMA}\n${context}`, "utf8"));
    const ciphertext = Buffer.concat([cipher.update(bytes), cipher.final()]);
    return Buffer.from(JSON.stringify({
      schema: ENCRYPTED_SCHEMA,
      iv: iv.toString("base64"),
      ciphertext: ciphertext.toString("base64"),
      tag: cipher.getAuthTag().toString("base64"),
    }), "utf8");
  }

  private unseal(bytes: Buffer, key: Buffer, context: string, maxBytes: number): Buffer {
    const envelope = JSON.parse(bytes.toString("utf8")) as unknown;
    if (!record(envelope) || !fields(envelope, ["schema", "iv", "ciphertext", "tag"])
        || envelope.schema !== ENCRYPTED_SCHEMA) throw sharingStorageError();
    const iv = decode(envelope.iv, 12);
    const tag = decode(envelope.tag, 16);
    if (iv.length !== 12 || tag.length !== 16) throw sharingStorageError();
    const decipher = createDecipheriv("aes-256-gcm", key, iv);
    decipher.setAAD(Buffer.from(`${ENCRYPTED_SCHEMA}\n${context}`, "utf8"));
    decipher.setAuthTag(tag);
    return Buffer.concat([decipher.update(decode(envelope.ciphertext, maxBytes)), decipher.final()]);
  }

  private sealState(state: SharingState): Buffer {
    const bytes = Buffer.from(JSON.stringify(state), "utf8");
    if (bytes.length > STATE_MAX_BYTES) {
      throw new SharingError(503, "sharing_storage_full", "Sharing state reached its bounded storage limit.");
    }
    return this.seal(bytes, this.stateKey, "state");
  }

  private save(state: SharingState): void {
    const bytes = this.sealState(state);
    if (bytes.length > this.budgets.totalBytes) {
      throw new SharingError(413, "sharing_total_storage_exceeded", "Sharing storage budget cannot fit its initial encrypted state.");
    }
    atomicWrite(this.path, bytes);
  }

  private load(): SharingState {
    try {
      const bytes = this.unseal(
        readPrivate(this.path, encryptedMax(STATE_MAX_BYTES)), this.stateKey, "state", STATE_MAX_BYTES,
      );
      return validateState(JSON.parse(bytes.toString("utf8")) as unknown);
    } catch { throw sharingStorageError(); }
  }

  private withLock<Result>(operation: () => Result): Result {
    const deadline = Date.now() + 1_000;
    let fd: number;
    for (;;) {
      try {
        fd = openSync(this.lockPath, constants.O_CREAT | constants.O_EXCL | constants.O_WRONLY, 0o600);
        try {
          writeFileSync(fd, JSON.stringify({ pid: process.pid, token: randomBytes(16).toString("hex") }));
          fsyncSync(fd);
        } catch (error) {
          closeSync(fd);
          unlinkSync(this.lockPath);
          throw error;
        }
        break;
      } catch (error) {
        if ((error as NodeJS.ErrnoException).code !== "EEXIST") throw sharingStorageError();
        this.recoverDeadOwner();
        if (Date.now() >= deadline) {
          throw new SharingError(503, "sharing_storage_busy", "Sharing storage is busy; retry with a new nonce.");
        }
        Atomics.wait(waitCell, 0, 0, 10);
      }
    }
    try { return operation(); }
    catch (error) {
      if (error instanceof SharingError) throw error;
      throw sharingStorageError();
    }
    finally {
      closeSync(fd);
      unlinkSync(this.lockPath);
    }
  }

  private recoverDeadOwner(): void {
    let guard: number;
    try {
      guard = openSync(this.recoveryPath, constants.O_CREAT | constants.O_EXCL | constants.O_WRONLY, 0o600);
    } catch { return; }
    try {
      writeFileSync(guard, JSON.stringify({ pid: process.pid }));
      fsyncSync(guard);
      if (!existsSync(this.lockPath)) return;
      let owner: unknown;
      let original: Buffer;
      try {
        original = readPrivate(this.lockPath, 1024);
        owner = JSON.parse(original.toString("utf8"));
      }
      catch { return; }
      if (!record(owner) || !Number.isSafeInteger(owner.pid) || Number(owner.pid) < 1) return;
      try { process.kill(Number(owner.pid), 0); }
      catch (error) {
        if ((error as NodeJS.ErrnoException).code === "ESRCH") {
          try {
            // A live writer may have released/exited and been replaced while
            // liveness was checked. Never remove the replacement writer's lock.
            if (readPrivate(this.lockPath, 1024).equals(original)) unlinkSync(this.lockPath);
          } catch { return; }
        }
      }
    } finally {
      closeSync(guard);
      unlinkSync(this.recoveryPath);
    }
  }
}
