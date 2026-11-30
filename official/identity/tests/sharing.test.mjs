import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash, randomBytes } from "node:crypto";
import { existsSync, readFileSync, readdirSync, unlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { Worker } from "node:worker_threads";
import test from "node:test";
import { SHARING_LIMITS } from "../dist/contract/sharing.js";
import { SharingInstanceAuthenticator, sharingRequestMessage } from "../dist/src/sharing/auth.js";
import { DEFAULT_SHARING_BUDGETS, sharingBudgets, sharingConfig, sharingMasterKey } from "../dist/src/sharing/config.js";
import { FileSharingRepository } from "../dist/src/sharing/file-store.js";
import { SHARING_TERMINAL_RETENTION_DAYS } from "../dist/src/sharing/repository.js";
import { SharingError } from "../dist/src/sharing/errors.js";
import { SharingService } from "../dist/src/sharing/service.js";
import { fixture, payload, signedHeaders } from "./sharing-fixtures.mjs";

function rejects(code, status) {
  return (error) => {
    assert.equal(error.code, code);
    if (status !== undefined) assert.equal(error.status, status);
    return true;
  };
}

function diskBytes(directory) {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => entry.isDirectory()
    ? diskBytes(join(directory, entry.name)) : [readFileSync(join(directory, entry.name))]);
}

function damaged(bytes, field) {
  const value = JSON.parse(bytes.toString("utf8"));
  const raw = Buffer.from(value[field], "base64");
  raw[0] ^= 0x80;
  value[field] = raw.toString("base64");
  return JSON.stringify(value);
}

test("sharing is opt-in and its key is exactly 32 canonical base64 bytes", () => {
  const key = randomBytes(32).toString("base64");
  assert.equal(sharingConfig({}, false), null);
  assert.equal(sharingConfig({ OC_SHARING_MASTER_KEY_B64: key }, true), null);
  assert.throws(() => sharingConfig({ OC_SHARING_ENABLED: "1" }, false), /requires OC_HOME_ENABLED/);
  assert.throws(() => sharingConfig({ OC_SHARING_ENABLED: "1" }, true), /OC_SHARING_STATE_DIR/);
  for (const value of ["", key.trimEnd().slice(0, -1), ` ${key}`, `${key}\n`,
    key.replace(/=$/, "=="), "a".repeat(44), "!!!!", randomBytes(31).toString("base64"),
    randomBytes(33).toString("base64"), Buffer.alloc(32, 255).toString("base64url")]) {
    assert.throws(() => sharingMasterKey(value), /exactly 32/);
  }
  assert.equal(sharingMasterKey(key).length, 32);
  assert.deepEqual(sharingConfig({
    OC_SHARING_ENABLED: "1", OC_SHARING_STATE_DIR: "private-state", OC_SHARING_MASTER_KEY_B64: key,
  }, true), { stateDir: "private-state", masterKeyBase64: key, budgets: DEFAULT_SHARING_BUDGETS });
});

test("sharing budgets are conservative by default and accept only positive safe decimal integers", () => {
  assert.deepEqual(sharingBudgets({}), DEFAULT_SHARING_BUDGETS);
  assert.deepEqual(sharingBudgets({
    OC_SHARING_STORAGE_MAX_BYTES: "10000", OC_SHARING_SENDER_MAX_BYTES: "2000", OC_SHARING_SENDER_MAX_ITEMS: "2",
  }), { totalBytes: 10000, senderBytes: 2000, senderItems: 2 });
  for (const name of ["OC_SHARING_STORAGE_MAX_BYTES", "OC_SHARING_SENDER_MAX_BYTES", "OC_SHARING_SENDER_MAX_ITEMS"]) {
    for (const value of ["", " ", "0", "-1", "1.5", "1e9", "+1", "01", " 2", "2\n", "2\r\n", "2\t", "9007199254740992"]) {
      assert.throws(() => sharingBudgets({ [name]: value }), /positive safe decimal integer/);
    }
  }
});

test("atomic per-sender item/byte and global disk budgets reject before publishing a package; replay is free", () => {
  for (const [budgets, code] of [
    [{ ...DEFAULT_SHARING_BUDGETS, senderItems: 1 }, "sharing_sender_items_exceeded"],
    [{ ...DEFAULT_SHARING_BUDGETS, senderBytes: 1600 }, "sharing_sender_storage_exceeded"],
    [{ ...DEFAULT_SHARING_BUDGETS, totalBytes: 2000 }, "sharing_total_storage_exceeded"],
  ]) {
    const context = fixture();
    try {
      const limited = new FileSharingRepository(context.sharingStateDirectory, context.masterKey, { budgets });
      const service = new SharingService(context.homeRepository, limited, context.clock);
      const input = payload(context);
      const first = service.send(context.senderPrincipal, input);
      const stateBefore = readFileSync(limited.path);
      const packageNames = readdirSync(limited.packagesDirectory);
      assert.equal(service.send(context.senderPrincipal, input).replayed, true);
      assert.deepEqual(readFileSync(limited.path), stateBefore, "accepted replay does not even rewrite the encrypted index");
      assert.throws(() => service.send(context.senderPrincipal, { ...input, intent_id: "budget-second" }), rejects(code, 413));
      assert.deepEqual(readdirSync(limited.packagesDirectory), packageNames);
      assert.deepEqual(readFileSync(limited.path), stateBefore);
      assert.equal(service.sendStatus(context.senderPrincipal, input.intent_id).item.id, first.item.id);
      assert.deepEqual(service.sendStatus(context.senderPrincipal, "budget-second"), { state: "not_found" });
      assert.notEqual(service.revoke(context.senderPrincipal, { share_id: first.item.id }).item.revoked_at, null,
        "admission keeps control headroom for revoking the accepted share");
    } finally { context.close(); }
  }
});

test("maintenance dry-run preserves bytes and confirm removes only authenticated expired/revoked packages", () => {
  const context = fixture();
  try {
    const expired = context.service.send(context.senderPrincipal, payload(context, { expires_in_days: 1 })).item;
    context.advance(86400_000);
    const active = context.service.send(context.senderPrincipal, payload(context, { intent_id: "active" })).item;
    const revoked = context.service.send(context.senderPrincipal, payload(context, { intent_id: "revoked" })).item;
    context.service.revoke(context.senderPrincipal, { share_id: revoked.id });
    const homeBefore = readFileSync(context.homeRepository.path);
    const stateBefore = readFileSync(context.repository.path);
    const orphan = `share_${randomBytes(18).toString("base64url")}.enc`;
    writeFileSync(join(context.repository.packagesDirectory, orphan),
      readFileSync(join(context.repository.packagesDirectory, `${active.id}.enc`)), { mode: 0o600 });
    const unmanaged = join(context.repository.packagesDirectory, "operator-note");
    writeFileSync(unmanaged, "not a managed package");
    const maintenance = new FileSharingRepository(context.sharingStateDirectory, context.masterKey, {
      initialize: false, recoverUncommitted: false,
    });

    const revokedPath = join(context.repository.packagesDirectory, `${revoked.id}.enc`);
    const revokedBytes = readFileSync(revokedPath);
    writeFileSync(revokedPath, damaged(revokedBytes, "tag"));
    assert.throws(() => maintenance.maintainPackages(true, context.clock()), rejects("sharing_storage_unavailable", 503));
    assert.equal(existsSync(join(context.repository.packagesDirectory, `${expired.id}.enc`)), true,
      "the complete plan is authenticated before deleting even the earlier valid candidate");
    writeFileSync(revokedPath, revokedBytes);
    const dryRun = maintenance.maintainPackages(false, context.clock());
    assert.equal(dryRun.mode, "dry-run");
    assert.equal(dryRun.candidates.length, 2);
    assert.equal(dryRun.removed_count, 0);
    assert.equal(readdirSync(context.repository.packagesDirectory).length, 5);
    assert.deepEqual(readFileSync(context.repository.path), stateBefore);
    const cleaned = maintenance.maintainPackages(true, context.clock());
    assert.equal(cleaned.removed_count, 2);
    assert.equal(cleaned.removed_bytes, dryRun.reclaimable_bytes);
    assert.equal(existsSync(join(context.repository.packagesDirectory, `${active.id}.enc`)), true);
    assert.equal(existsSync(join(context.repository.packagesDirectory, orphan)), true);
    assert.equal(readFileSync(unmanaged, "utf8"), "not a managed package");
    assert.deepEqual(readFileSync(context.homeRepository.path), homeBefore);
    assert.deepEqual(readFileSync(context.repository.path), stateBefore);
    assert.equal(context.service.sendStatus(context.senderPrincipal, "revoked").item.revoked_at !== null, true);
    assert.equal(context.service.item(context.senderPrincipal, expired.id).item.body, expired.body);
    assert.equal(context.service.item(context.recipientPrincipal, expired.id).item.body, "",
      "the envelope survives maintenance; an expired message is no longer served to its recipient");
    assert.throws(() => context.service.package(context.recipientPrincipal, expired.id), rejects("share_expired", 410));
    assert.throws(() => context.service.package(context.recipientPrincipal, revoked.id), rejects("share_revoked", 410));
    assert.equal(maintenance.maintainPackages(true, context.clock()).already_missing_count, 2);
  } finally { context.close(); }
});

test("the maintenance CLI defaults to dry-run, requires explicit confirm and retains intent/revoke facts", () => {
  const context = fixture();
  try {
    const bytes = Buffer.alloc(16 * 1024, 0x71);
    const digest = createHash("sha256").update(bytes).digest("hex");
    const input = payload(context, {
      package_base64: bytes.toString("base64"), package_digest: digest,
      human_confirmation: { draft_revision: 3, package_digest: digest, confirmed_at: new Date(context.clock()).toISOString() },
    });
    const item = context.service.send(context.senderPrincipal, input).item;
    context.service.revoke(context.senderPrincipal, { share_id: item.id });
    const stateBefore = readFileSync(context.repository.path);
    const homeBefore = readFileSync(context.homeRepository.path);
    const limitedBytes = new SharingService(context.homeRepository, new FileSharingRepository(
      context.sharingStateDirectory, context.masterKey, { budgets: { ...DEFAULT_SHARING_BUDGETS, senderBytes: 30 * 1024 } },
    ), context.clock);
    assert.throws(() => limitedBytes.send(context.senderPrincipal, { ...input, intent_id: "before-clean" }),
      rejects("sharing_sender_storage_exceeded", 413));
    const run = (...args) => spawnSync(process.execPath, [
      fileURLToPath(new URL("../dist/src/sharing/maintenance.js", import.meta.url)), ...args,
    ], { env: { ...process.env, OC_SHARING_STATE_DIR: context.sharingStateDirectory,
      OC_SHARING_MASTER_KEY_B64: context.masterKey }, encoding: "utf8" });
    const preview = run();
    assert.equal(preview.status, 0, preview.stderr);
    assert.equal(JSON.parse(preview.stdout).mode, "dry-run");
    assert.equal(readdirSync(context.repository.packagesDirectory).length, 1);
    assert.equal(run("--unknown").status, 1);
    assert.equal(run("--confirm", "--dry-run").status, 1);
    const wrongTarget = spawnSync(process.execPath, [
      fileURLToPath(new URL("../dist/src/sharing/maintenance.js", import.meta.url)), "--confirm",
    ], { env: { ...process.env, OC_SHARING_STATE_DIR: context.homeDirectory,
      OC_SHARING_MASTER_KEY_B64: context.masterKey }, encoding: "utf8" });
    assert.equal(wrongTarget.status, 1);
    assert.deepEqual(readFileSync(context.homeRepository.path), homeBefore);
    const confirmed = run("--confirm");
    assert.equal(confirmed.status, 0, confirmed.stderr);
    assert.equal(JSON.parse(confirmed.stdout).removed_count, 1);
    assert.deepEqual(readFileSync(context.repository.path), stateBefore);
    assert.notEqual(context.service.sendStatus(context.senderPrincipal, "intent-test-001").item.revoked_at, null);
    assert.equal(context.service.send(context.senderPrincipal, input).replayed, true);
    assert.deepEqual(readdirSync(context.repository.packagesDirectory), []);
    const limitedItems = new SharingService(context.homeRepository, new FileSharingRepository(
      context.sharingStateDirectory, context.masterKey, { budgets: { ...DEFAULT_SHARING_BUDGETS, senderItems: 1 } },
    ), context.clock);
    assert.equal(limitedItems.send(context.senderPrincipal, payload(context, { intent_id: "new-slot" })).replayed, false,
      "a revoked envelope holds no item slot");
    assert.throws(() => limitedItems.send(context.senderPrincipal, payload(context, { intent_id: "second-live" })),
      rejects("sharing_sender_items_exceeded", 413));
    assert.equal(limitedBytes.send(context.senderPrincipal, { ...input, intent_id: "after-clean" }).replayed, false,
      "only the removed package bytes are released; retained envelopes remain charged");
  } finally { context.close(); }
});

test("concurrent file repositories cannot oversubscribe a sender's last retained-item slot", async () => {
  const context = fixture();
  try {
    const modules = Object.fromEntries([
      ["home", "../dist/src/home/file-store.js"], ["store", "../dist/src/sharing/file-store.js"],
      ["service", "../dist/src/sharing/service.js"],
    ].map(([name, path]) => [name, new URL(path, import.meta.url).href]));
    const source = `
      const { workerData: d, parentPort } = require("node:worker_threads");
      Promise.all([import(d.modules.home), import(d.modules.store), import(d.modules.service)]).then(([h,s,a]) => {
        const home = new h.FileHomeRepository(d.home);
        const store = new s.FileSharingRepository(d.directory, d.key, {budgets:d.budgets});
        try {
          new a.SharingService(home, store).send(d.principal, {...d.input,intent_id:d.id});
          parentPort.postMessage("accepted");
        } catch (error) {
          if (error.code !== "sharing_sender_items_exceeded") throw error;
          parentPort.postMessage("quota");
        }
      }).catch((error) => { throw error; });
    `;
    const results = await Promise.all(["a", "b", "c"].map((id) => new Promise((resolve, reject) => {
      const worker = new Worker(source, { eval: true, workerData: {
        modules, id, home: context.homeDirectory, directory: context.sharingStateDirectory, key: context.masterKey,
        budgets: { ...DEFAULT_SHARING_BUDGETS, senderItems: 1 }, principal: context.senderPrincipal, input: payload(context),
      } });
      let result;
      worker.on("message", (value) => { result = value; });
      worker.once("error", reject);
      worker.once("exit", (code) => code === 0 ? resolve(result) : reject(new Error(`quota writer exited ${code}`)));
    })));
    assert.equal(results.filter((result) => result === "accepted").length, 1);
    assert.equal(context.repository.inspect((state) => state.shares.length), 1);
    assert.equal(readdirSync(context.repository.packagesDirectory).length, 1);
  } finally { context.close(); }
});

test("ShareRecord and opaque package persist independently of Home and are encrypted at rest", () => {
  const context = fixture();
  try {
    const homeBefore = readFileSync(context.homeRepository.path);
    const input = payload(context);
    const accepted = context.service.send(context.senderPrincipal, input);
    assert.equal(accepted.replayed, false);
    assert.equal(accepted.item.sender_account_id, context.sender.account.id);
    assert.equal(accepted.item.source_instance_id, context.senderPrincipal.instanceId);
    assert.equal(Date.parse(accepted.item.expires_at) - Date.parse(accepted.item.created_at), 7 * 86400_000);
    assert.deepEqual(readFileSync(context.homeRepository.path), homeBefore);
    for (const bytes of diskBytes(context.sharingStateDirectory)) {
      const disk = bytes.toString("utf8");
      for (const secret of [input.subject, input.body, input.package_base64, input.intent_id,
        context.sender.account.id, Buffer.from(input.package_base64, "base64").toString()]) {
        assert.equal(disk.includes(secret), false, "sharing storage must contain only encrypted private content");
      }
    }
    const restarted = new SharingService(context.homeRepository,
      new FileSharingRepository(context.sharingStateDirectory, context.masterKey), context.clock);
    assert.deepEqual(restarted.item(context.recipientPrincipal, accepted.item.id), { item: accepted.item });
    assert.deepEqual(restarted.package(context.recipientPrincipal, accepted.item.id), {
      package_base64: input.package_base64, digest: input.package_digest, size: accepted.item.package_size,
    });
    assert.deepEqual(restarted.sendStatus(context.senderPrincipal, input.intent_id), {
      state: "accepted", item: accepted.item,
    });
    assert.equal(restarted.send(context.senderPrincipal, input).replayed, true);
    assert.equal(restarted.mailbox(context.senderPrincipal, "sent").items.length, 1);
    assert.equal(restarted.status({ account: context.recipient.account, instanceId: null }).instance_id, null);
  } finally { context.close(); }
});

test("authenticated encryption rejects state, package, context swaps, and the wrong master key", () => {
  const context = fixture();
  try {
    const first = context.service.send(context.senderPrincipal, payload(context)).item;
    const second = context.service.send(context.senderPrincipal, payload(context, { intent_id: "second" })).item;
    const stateBytes = readFileSync(context.repository.path);
    writeFileSync(context.repository.path, damaged(stateBytes, "ciphertext"));
    assert.throws(() => context.service.item(context.senderPrincipal, first.id), rejects("sharing_storage_unavailable", 503));
    assert.throws(() => new FileSharingRepository(context.sharingStateDirectory, context.masterKey),
      rejects("sharing_storage_unavailable", 503));
    writeFileSync(context.repository.path, stateBytes);
    assert.throws(() => new FileSharingRepository(context.sharingStateDirectory, randomBytes(32).toString("base64")),
      rejects("sharing_storage_unavailable", 503));
    const firstPath = join(context.repository.packagesDirectory, `${first.id}.enc`);
    const secondPath = join(context.repository.packagesDirectory, `${second.id}.enc`);
    const firstBytes = readFileSync(firstPath);
    writeFileSync(firstPath, damaged(firstBytes, "tag"));
    assert.throws(() => context.service.package(context.recipientPrincipal, first.id),
      rejects("sharing_storage_unavailable", 503));
    writeFileSync(firstPath, readFileSync(secondPath));
    assert.throws(() => context.service.package(context.recipientPrincipal, first.id),
      rejects("sharing_storage_unavailable", 503));
    writeFileSync(firstPath, firstBytes);
    assert.equal(context.service.package(context.recipientPrincipal, first.id).digest, first.package_digest);
  } finally { context.close(); }
});

test("sender/recipient ACLs apply to detail, mailbox, package, status and revoke", () => {
  const context = fixture();
  try {
    const accepted = context.service.send(context.senderPrincipal, payload(context));
    const id = accepted.item.id;
    assert.equal(context.service.mailbox(context.senderPrincipal, "sent").items.length, 1);
    assert.equal(context.service.mailbox(context.senderPrincipal, "inbox").items.length, 0);
    assert.equal(context.service.mailbox(context.recipientPrincipal, "inbox").items[0].id, id);
    assert.equal(context.service.mailbox(context.recipientPrincipal, "sent").items.length, 0);
    assert.equal(context.service.mailbox(context.strangerPrincipal, "inbox").items.length, 0);
    assert.throws(() => context.service.item(context.strangerPrincipal, id), rejects("share_not_found", 404));
    assert.throws(() => context.service.package(context.strangerPrincipal, id), rejects("share_not_found", 404));
    assert.deepEqual(context.service.sendStatus(context.recipientPrincipal, "intent-test-001"), { state: "not_found" });
    assert.throws(() => context.service.revoke(context.recipientPrincipal, { share_id: id }),
      rejects("share_sender_required", 403));
    assert.throws(() => context.service.revoke(context.strangerPrincipal, { share_id: id }),
      rejects("share_not_found", 404));
    assert.throws(() => context.service.send({ account: context.sender.account, instanceId: null }, payload(context)),
      rejects("instance_signature_required", 403));
    assert.throws(() => context.service.send(context.senderPrincipal, payload(context, {
      intent_id: "unknown", recipients: ["acct_unknown"],
    })), rejects("unknown_recipient", 400));
    assert.deepEqual(context.service.sendStatus(context.senderPrincipal, "unknown"), { state: "not_found" });
    assert.equal(readdirSync(context.repository.packagesDirectory).length, 1);
    assert.throws(() => context.service.send(context.senderPrincipal, payload(context, {
      intent_id: "forged", sender: context.stranger.account.id,
    })), rejects("invalid_sharing_request", 400));
  } finally { context.close(); }
});

test("idempotency is owner+intent+immutable content, including recovery after a lost response", async () => {
  const context = fixture();
  try {
    const input = payload(context);
    const results = await Promise.all(Array.from({ length: 5 }, () => Promise.resolve().then(() =>
      context.service.send(context.senderPrincipal, input))));
    assert.equal(results.filter((result) => !result.replayed).length, 1);
    assert.equal(new Set(results.map((result) => result.item.id)).size, 1);
    assert.equal(context.service.sendStatus(context.senderPrincipal, input.intent_id).state, "accepted");
    for (const change of [{ body: "edited" }, { subject: "edited" }, { draft_revision: 4,
      human_confirmation: { ...input.human_confirmation, draft_revision: 4 } },
    { expires_in_days: 1 }, { recipients: [context.stranger.account.id] }, { draft_id: "another-draft" }]) {
      assert.throws(() => context.service.send(context.senderPrincipal, { ...input, ...change }),
        rejects("sharing_intent_conflict", 409));
    }
    context.advance(3600_000);
    assert.equal(context.service.send(context.senderPrincipal, input).replayed, true,
      "an already accepted intent is not a new send and does not require re-confirmation");
    const refreshed = {
      ...input, human_confirmation: { ...input.human_confirmation, confirmed_at: new Date(context.clock()).toISOString() },
    };
    assert.equal(context.service.send(context.senderPrincipal, refreshed).replayed, true);
    assert.equal(context.service.send(context.recipientPrincipal, payload(context, {
      recipients: [context.sender.account.id],
    })).replayed, false, "another owner has an independent intent namespace");
    assert.equal(context.service.mailbox(context.senderPrincipal, "sent").items.length, 1);
  } finally { context.close(); }
});

test("bounded Unicode/body/package input, strict base64, revisions, confirmation and expiry validation", () => {
  const context = fixture();
  try {
    const valid = payload(context);
    const bad = [
      [{ recipients: [] }, "invalid_recipients", 400],
      [{ recipients: Array(11).fill(context.recipient.account.id) }, "invalid_recipients", 400],
      [{ recipients: [context.recipient.account.id, context.recipient.account.id] }, "invalid_recipients", 400],
      [{ subject: "😀".repeat(161) }, "invalid_subject", 400],
      [{ body: "a".repeat(64 * 1024 + 1) }, "sharing_body_too_large", 413],
      [{ body: "中".repeat(21846) }, "sharing_body_too_large", 413],
      [{ body: "\ud800" }, "invalid_body", 400],
      [{ package_base64: "!!!!" }, "invalid_package_base64", 400],
      [{ package_base64: "YQ" }, "invalid_package_base64", 400],
      [{ package_base64: "YR==" }, "invalid_package_base64", 400],
      [{ package_base64: `${valid.package_base64}\n` }, "invalid_package_base64", 400],
      [{ package_base64: "_w==" }, "invalid_package_base64", 400],
      [{ package_digest: "0".repeat(64) }, "package_digest_mismatch", 400],
      [{ draft_revision: 0 }, "invalid_sharing_request", 400],
      [{ draft_revision: "3" }, "invalid_sharing_request", 400],
      [{ expires_in_days: 0 }, "invalid_sharing_expiry", 400],
      [{ expires_in_days: 31 }, "invalid_sharing_expiry", 400],
      [{ expires_in_days: 1.5 }, "invalid_sharing_expiry", 400],
      [{ human_confirmation: { ...valid.human_confirmation, draft_revision: 4 } }, "invalid_human_confirmation", 400],
      [{ human_confirmation: { ...valid.human_confirmation, package_digest: "0".repeat(64) } }, "invalid_human_confirmation", 400],
      [{ human_confirmation: { ...valid.human_confirmation, confirmed_at: new Date(context.clock() - 301_000).toISOString() } },
        "human_confirmation_expired", 400],
      [{ human_confirmation: { ...valid.human_confirmation, confirmed_at: new Date(context.clock() + 301_000).toISOString() } },
        "human_confirmation_expired", 400],
    ];
    for (const [change, code, status] of bad) {
      assert.throws(() => context.service.send(context.senderPrincipal, { ...valid, ...change }), rejects(code, status));
    }
    const bytes = Buffer.alloc(SHARING_LIMITS.package_max_bytes, 0xc3);
    const digest = createHash("sha256").update(bytes).digest("hex");
    const input = payload(context, {
      subject: "😀".repeat(160), body: "a".repeat(64 * 1024),
      package_base64: bytes.toString("base64"), package_digest: digest, expires_in_days: 30,
      human_confirmation: { ...valid.human_confirmation, package_digest: digest },
    });
    const accepted = context.service.send(context.senderPrincipal, input).item;
    assert.equal(accepted.package_size, 8 * 1024 * 1024);
    assert.equal(context.service.package(context.recipientPrincipal, accepted.id).size, bytes.length);
    const tooBig = Buffer.alloc(SHARING_LIMITS.package_max_bytes + 1);
    assert.throws(() => context.service.send(context.senderPrincipal, {
      ...valid, intent_id: "oversized", package_base64: tooBig.toString("base64"),
    }), rejects("sharing_package_too_large", 413));
    assert.equal(context.service.mailbox(context.senderPrincipal, "sent").items.length, 1);
  } finally { context.close(); }
});

test("expiry and sender revoke stop future downloads but preserve mailbox evidence and downloaded bytes", () => {
  const context = fixture();
  try {
    const first = context.service.send(context.senderPrincipal, payload(context, { expires_in_days: 1 })).item;
    const downloaded = context.service.package(context.recipientPrincipal, first.id);
    context.advance(24 * 3600_000);
    assert.throws(() => context.service.package(context.recipientPrincipal, first.id), rejects("share_expired", 410));
    assert.throws(() => context.service.package(context.senderPrincipal, first.id), rejects("share_expired", 410));
    assert.equal(context.service.item(context.recipientPrincipal, first.id).item.id, first.id);
    const second = context.service.send(context.senderPrincipal, payload(context, { intent_id: "revoke" })).item;
    const revoked = context.service.revoke(context.senderPrincipal, { share_id: second.id }).item;
    assert.notEqual(revoked.revoked_at, null);
    context.advance(1000);
    assert.equal(context.service.revoke(context.senderPrincipal, { share_id: second.id }).item.revoked_at, revoked.revoked_at);
    assert.throws(() => context.service.package(context.recipientPrincipal, second.id), rejects("share_revoked", 410));
    assert.throws(() => context.service.package(context.strangerPrincipal, second.id), rejects("share_not_found", 404));
    assert.equal(context.service.mailbox(context.recipientPrincipal, "inbox").items.length, 2);
    const restarted = new SharingService(context.homeRepository,
      new FileSharingRepository(context.sharingStateDirectory, context.masterKey), context.clock);
    assert.throws(() => restarted.package(context.recipientPrincipal, second.id), rejects("share_revoked", 410));
    assert.equal(downloaded.package_base64, payload(context).package_base64);
  } finally { context.close(); }
});

test("revoked and expired shares hold no item slot, so a sender is never locked out for life", () => {
  const context = fixture();
  try {
    const limited = new FileSharingRepository(context.sharingStateDirectory, context.masterKey, {
      budgets: { ...DEFAULT_SHARING_BUDGETS, senderItems: 1 }, clock: context.clock,
    });
    const service = new SharingService(context.homeRepository, limited, context.clock);
    const first = service.send(context.senderPrincipal, payload(context, { intent_id: "slot-1" })).item;
    assert.throws(() => service.send(context.senderPrincipal, payload(context, { intent_id: "slot-2" })),
      rejects("sharing_sender_items_exceeded", 413));
    service.revoke(context.senderPrincipal, { share_id: first.id });
    service.send(context.senderPrincipal, payload(context, { intent_id: "slot-2", expires_in_days: 1 }));
    assert.throws(() => service.send(context.senderPrincipal, payload(context, { intent_id: "slot-3" })),
      rejects("sharing_sender_items_exceeded", 413));
    context.advance(24 * 3600_000);
    assert.equal(service.send(context.senderPrincipal, payload(context, { intent_id: "slot-3" })).replayed, false);
    assert.equal(limited.inspect((state) => state.shares.length), 3, "terminal envelopes are still retained here");
  } finally { context.close(); }
});

test("a recipient stops reading the message once a share is revoked or expired; the sender keeps their record", () => {
  const context = fixture();
  try {
    const input = payload(context, { expires_in_days: 1 });
    const expiring = context.service.send(context.senderPrincipal, input).item;
    const revoking = context.service.send(context.senderPrincipal, payload(context, { intent_id: "to-revoke" })).item;
    const inbox = () => context.service.mailbox(context.recipientPrincipal, "inbox").items;
    assert.equal(context.service.item(context.recipientPrincipal, expiring.id).item.body, input.body);
    assert.ok(inbox().every((item) => item.subject === input.subject && item.body === input.body));

    context.service.revoke(context.senderPrincipal, { share_id: revoking.id });
    const revoked = context.service.item(context.recipientPrincipal, revoking.id).item;
    assert.deepEqual([revoked.subject, revoked.body], ["", ""]);
    assert.notEqual(revoked.revoked_at, null);
    assert.deepEqual(Object.keys(revoked).sort(), Object.keys(revoking).sort(), "the record keeps its shape");
    assert.equal(revoked.package_digest, revoking.package_digest);
    assert.equal(inbox().find((item) => item.id === revoking.id).body, "");
    assert.equal(inbox().find((item) => item.id === expiring.id).body, input.body);

    context.advance(24 * 3600_000);
    const expired = context.service.item(context.recipientPrincipal, expiring.id).item;
    assert.deepEqual([expired.subject, expired.body, expired.revoked_at], ["", "", null]);
    assert.ok(inbox().every((item) => item.subject === "" && item.body === ""));

    for (const id of [expiring.id, revoking.id]) {
      assert.equal(context.service.item(context.senderPrincipal, id).item.body, input.body);
    }
    assert.ok(context.service.mailbox(context.senderPrincipal, "sent").items
      .every((item) => item.subject === input.subject && item.body === input.body));
    assert.equal(context.service.sendStatus(context.senderPrincipal, "to-revoke").item.body, input.body);
    assert.throws(() => context.service.item(context.strangerPrincipal, revoking.id), rejects("share_not_found", 404));
  } finally { context.close(); }
});

test("terminal envelopes and their packages leave after the retention window; a replay never recreates one silently", () => {
  const context = fixture();
  try {
    const day = 24 * 3600_000;
    const input = payload(context, { expires_in_days: 1 });
    const expiring = context.service.send(context.senderPrincipal, input).item;
    const revoking = context.service.send(context.senderPrincipal, payload(context, { intent_id: "to-revoke" })).item;
    const live = context.service.send(context.senderPrincipal, payload(context, { intent_id: "live", expires_in_days: 30 })).item;
    context.service.revoke(context.senderPrincipal, { share_id: revoking.id });
    const ids = () => context.repository.inspect((state) => state.shares.map((share) => share.item.id).sort());
    const packages = () => readdirSync(context.repository.packagesDirectory).sort();
    const touch = () => context.repository.update((state) => { state.nonces.push({
      digest: randomBytes(32).toString("hex"), expires_at: Math.floor(context.clock() / 1000) + 300,
    }); });

    context.advance(SHARING_TERMINAL_RETENTION_DAYS * day - 1000);
    touch();
    assert.deepEqual(ids(), [expiring.id, revoking.id, live.id].sort(), "nothing leaves inside the window");
    assert.equal(packages().length, 3);

    context.advance(2000);
    touch();
    assert.deepEqual(ids(), [expiring.id, live.id].sort(), "the revoked share left 30 days after its revoke");
    assert.deepEqual(packages(), [`${expiring.id}.enc`, `${live.id}.enc`].sort());

    context.advance(day);
    assert.deepEqual(ids(), [expiring.id, live.id].sort(), "reads never prune");
    touch();
    assert.deepEqual(ids(), [live.id], "the expired share left 30 days after its expiry; the expired live one waits its own window");
    assert.deepEqual(packages(), [`${live.id}.enc`]);

    assert.throws(() => context.service.item(context.recipientPrincipal, expiring.id), rejects("share_not_found", 404));
    assert.deepEqual(context.service.sendStatus(context.senderPrincipal, input.intent_id), { state: "not_found" });
    // The original request carries its original confirmation: it cannot create a share again.
    assert.throws(() => context.service.send(context.senderPrincipal, input), rejects("human_confirmation_expired", 400));
    assert.throws(() => context.service.send(context.senderPrincipal, { ...input, body: "different" }),
      rejects("human_confirmation_expired", 400));
    assert.deepEqual(ids(), [live.id]);
    assert.deepEqual(packages(), [`${live.id}.enc`]);

    const restarted = new FileSharingRepository(context.sharingStateDirectory, context.masterKey, { clock: context.clock });
    assert.equal(restarted.inspect((state) => state.shares.length), 1);
  } finally { context.close(); }
});

test("mailbox pagination is bounded, deterministic and bound to the owner and folder", () => {
  const context = fixture();
  try {
    for (let index = 0; index < 5; index += 1) {
      context.service.send(context.senderPrincipal, payload(context, { intent_id: `page-${index}` }));
      context.advance(1000);
    }
    const first = context.service.mailbox(context.recipientPrincipal, "inbox", null, "2");
    const second = context.service.mailbox(context.recipientPrincipal, "inbox", first.next_cursor, "2");
    const third = context.service.mailbox(context.recipientPrincipal, "inbox", second.next_cursor, "2");
    assert.equal(first.schema, "oc.share-mailbox/1");
    assert.deepEqual([...first.items, ...second.items, ...third.items].map((item) => item.intent_id),
      ["page-4", "page-3", "page-2", "page-1", "page-0"]);
    assert.equal(third.next_cursor, null);
    for (const limit of ["0", "101", "-1", "1.5", "", "01"]) {
      assert.throws(() => context.service.mailbox(context.recipientPrincipal, "inbox", null, limit),
        rejects("invalid_sharing_limit", 400));
    }
    assert.throws(() => context.service.mailbox(context.senderPrincipal, "sent", first.next_cursor),
      rejects("invalid_sharing_cursor", 400));
    assert.throws(() => context.service.mailbox(context.recipientPrincipal, "sent", first.next_cursor),
      rejects("invalid_sharing_cursor", 400));
    assert.throws(() => context.service.mailbox(context.recipientPrincipal, "inbox", "not-a-cursor"),
      rejects("invalid_sharing_cursor", 400));
    assert.throws(() => context.service.mailbox(context.recipientPrincipal, "all"),
      rejects("invalid_sharing_folder", 400));
  } finally { context.close(); }
});

test("the signature is six exact UTF-8 lines without a trailing newline", () => {
  const body = Buffer.from('{"正文":"hello"}', "utf8");
  const message = sharingRequestMessage("POST", "/api/sharing/send?x=%E4%B8%AD&x=2", "1795680000", "nonce", body);
  assert.equal(message.toString("utf8"), [
    "oc.sharing-request/1", "POST", "/api/sharing/send?x=%E4%B8%AD&x=2",
    "1795680000", "nonce", createHash("sha256").update(body).digest("hex"),
  ].join("\n"));
  assert.notEqual(message.at(-1), 10);
  assert.equal(sharingRequestMessage("GET", "/api/sharing/status", "1", "n", Buffer.alloc(0)).toString().split("\n")[5],
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
});

test("instance signatures bind method/path/query/raw body and persist nonce replay protection through restart", () => {
  const context = fixture();
  try {
    const path = "/api/sharing/mailbox?folder=inbox&limit=2";
    const empty = Buffer.alloc(0);
    const headers = signedHeaders(context, { path });
    assert.equal(context.authenticator.authenticate(headers, "GET", path, empty).account.id, context.sender.account.id);
    const restarted = new SharingInstanceAuthenticator(context.homeRepository,
      new FileSharingRepository(context.sharingStateDirectory, context.masterKey), context.clock);
    assert.throws(() => restarted.authenticate(headers, "GET", path, empty), rejects("sharing_nonce_replayed", 409));
    const valid = signedHeaders(context, { path });
    for (const [method, target, body] of [
      ["POST", path, empty], ["GET", `${path}0`, empty], ["GET", path, Buffer.from(" ")],
    ]) {
      assert.throws(() => restarted.authenticate(valid, method, target, body),
        rejects("invalid_instance_signature", 401));
    }
    assert.equal(restarted.authenticate(valid, "GET", path, empty).instanceId, context.senderPrincipal.instanceId);
    assert.equal(context.repository.inspect((state) => state.nonces.length), 2);
    const fresh = signedHeaders(context);
    assert.equal(restarted.authenticate(fresh, "GET", "/api/sharing/status", empty).account.id, context.sender.account.id);
    assert.equal(context.repository.inspect((state) => state.nonces.length), 3);
    for (const bytes of diskBytes(context.sharingStateDirectory)) {
      assert.equal(bytes.toString().includes(headers["x-oc-nonce"]), false);
    }
  } finally { context.close(); }
});

test("unknown, inactive, unowned, stale or malformed signed identities are rejected without cookie fallback", () => {
  const context = fixture();
  try {
    const path = "/api/sharing/status";
    const body = Buffer.alloc(0);
    const invalid = [
      { "x-oc-instance-id": "unknown-instance" },
      { "x-oc-signature": randomBytes(64).toString("base64url") },
      { "x-oc-signature": `${"a".repeat(86)}==` },
      { "x-oc-nonce": "short" },
      { "x-oc-timestamp": "1e9" },
      { "x-oc-timestamp": `0${Math.floor(context.clock() / 1000)}` },
      { "x-oc-timestamp": ["1", "2"] },
    ];
    for (const changed of invalid) {
      assert.throws(() => context.authenticator.authenticate({ ...signedHeaders(context), ...changed }, "GET", path, body),
        rejects("invalid_instance_signature", 401));
    }
    for (const offset of [-301, 301]) {
      const headers = signedHeaders(context, { timestamp: String(Math.floor(context.clock() / 1000) + offset) });
      assert.throws(() => context.authenticator.authenticate(headers, "GET", path, body),
        rejects("sharing_signature_expired", 401));
    }
    const inactive = { read() {
      const state = context.homeRepository.read();
      return { ...state, instances: state.instances.map((item) => ({ ...item, status: "offline" })) };
    } };
    assert.throws(() => new SharingInstanceAuthenticator(inactive, context.repository, context.clock)
      .authenticate(signedHeaders(context), "GET", path, body), rejects("invalid_instance_signature", 401));
    const unowned = { read() { return { ...context.homeRepository.read(), accounts: [] }; } };
    assert.throws(() => new SharingInstanceAuthenticator(unowned, context.repository, context.clock)
      .authenticate(signedHeaders(context), "GET", path, body), rejects("invalid_instance_signature", 401));
    const boundary = signedHeaders(context, { timestamp: String(Math.floor(context.clock() / 1000) - 300) });
    context.authenticator.authenticate(boundary, "GET", path, body);
    context.advance(302_000);
    context.authenticator.authenticate(signedHeaders(context), "GET", path, body);
    assert.equal(context.repository.inspect((state) => state.nonces.length), 1);
  } finally { context.close(); }
});

test("independent repository objects and worker processes serialize writes instead of losing state", async () => {
  const context = fixture();
  try {
    const older = new FileSharingRepository(context.sharingStateDirectory, context.masterKey);
    context.service.send(context.senderPrincipal, payload(context));
    assert.equal(older.inspect((state) => state.shares.length), 1, "there is no stale in-memory state cache");
    const moduleUrl = new URL("../dist/src/sharing/file-store.js", import.meta.url).href;
    const source = `
      const { workerData, parentPort } = require("node:worker_threads");
      const { createHash } = require("node:crypto");
      import(workerData.moduleUrl).then(({ FileSharingRepository }) => {
        const repository = new FileSharingRepository(workerData.directory, workerData.key);
        for (let i = 0; i < 10; i += 1) repository.update((state) => {
          state.nonces.push({
            digest: createHash("sha256").update(workerData.id + ":" + i).digest("hex"),
            expires_at: 1893456000000,
          });
        });
        parentPort.postMessage("done");
      }).catch((error) => { throw error; });
    `;
    await Promise.all(["a", "b", "c"].map((id) => new Promise((resolve, reject) => {
      const worker = new Worker(source, { eval: true, workerData: {
        id, moduleUrl, directory: context.sharingStateDirectory, key: context.masterKey,
      } });
      worker.once("error", reject);
      worker.once("exit", (code) => code === 0 ? resolve() : reject(new Error(`writer exited ${code}`)));
    })));
    assert.equal(context.repository.inspect((state) => state.nonces.length), 30);
    assert.equal(context.repository.inspect((state) => state.shares.length), 1);
    assert.equal(readdirSync(context.sharingStateDirectory).some((name) => name.includes(".lock")), false);
  } finally { context.close(); }
});

test("failed transactions leave no partial send; missing state is not silently reset over existing packages", () => {
  const context = fixture();
  try {
    const before = readFileSync(context.repository.path);
    assert.throws(() => context.repository.update((_state, packages) => {
      packages.write(`share_${randomBytes(18).toString("base64url")}`, Buffer.from("never committed"));
      throw new SharingError(400, "transaction_rejected", "test failure before commit");
    }), rejects("transaction_rejected", 400));
    assert.deepEqual(readFileSync(context.repository.path), before);
    assert.deepEqual(readdirSync(context.repository.packagesDirectory), []);
    const item = context.service.send(context.senderPrincipal, payload(context)).item;
    const committed = readFileSync(context.repository.path);
    unlinkSync(context.repository.path);
    assert.throws(() => new FileSharingRepository(context.sharingStateDirectory, context.masterKey),
      rejects("sharing_storage_unavailable", 503));
    assert.equal(existsSync(context.repository.path), false);
    assert.equal(readdirSync(context.repository.packagesDirectory).length, 1);
    writeFileSync(context.repository.path, committed, { mode: 0o600 });
    const orphan = `share_${randomBytes(18).toString("base64url")}.enc`;
    writeFileSync(join(context.repository.packagesDirectory, orphan),
      readFileSync(join(context.repository.packagesDirectory, `${item.id}.enc`)), { mode: 0o600 });
    const staging = join(context.sharingStateDirectory, `.sharing-write-1-${randomBytes(12).toString("hex")}`);
    writeFileSync(staging, committed, { mode: 0o600 });
    const restarted = new FileSharingRepository(context.sharingStateDirectory, context.masterKey);
    assert.equal(restarted.inspect((state) => state.shares.length), 1);
    assert.deepEqual(readdirSync(context.repository.packagesDirectory), [`${item.id}.enc`]);
    assert.equal(existsSync(staging), false);
  } finally { context.close(); }
});

test("live file locks fail closed and a dead writer's lock is recovered without losing accepted records", () => {
  const context = fixture();
  const lockPath = join(context.sharingStateDirectory, ".sharing-state.lock");
  try {
    context.service.send(context.senderPrincipal, payload(context));
    writeFileSync(lockPath, JSON.stringify({ pid: process.pid }), { mode: 0o600 });
    assert.throws(() => context.repository.inspect((state) => state.shares.length),
      rejects("sharing_storage_busy", 503));
    unlinkSync(lockPath);
    const dead = spawnSync(process.execPath, ["-e", "process.exit(0)"], { stdio: "ignore" });
    assert.equal(dead.status, 0);
    writeFileSync(lockPath, JSON.stringify({ pid: dead.pid }), { mode: 0o600 });
    const restarted = new FileSharingRepository(context.sharingStateDirectory, context.masterKey);
    assert.equal(restarted.inspect((state) => state.shares.length), 1);
    assert.equal(existsSync(lockPath), false);
  } finally {
    if (existsSync(lockPath)) unlinkSync(lockPath);
    context.close();
  }
});

test("dead-writer recovery never unlinks a replacement live writer's lock", () => {
  const context = fixture();
  const lockPath = join(context.sharingStateDirectory, ".sharing-state.lock");
  const originalKill = process.kill;
  try {
    const dead = spawnSync(process.execPath, ["-e", "process.exit(0)"], { stdio: "ignore" });
    assert.equal(dead.status, 0);
    writeFileSync(lockPath, JSON.stringify({ pid: dead.pid, token: "old-writer" }), { mode: 0o600 });
    const replacement = JSON.stringify({ pid: process.pid, token: "replacement-live-writer" });
    let replaced = false;
    process.kill = function (pid, signal) {
      if (pid === dead.pid && !replaced) {
        replaced = true;
        writeFileSync(lockPath, replacement);
        throw Object.assign(new Error("the old writer exited"), { code: "ESRCH" });
      }
      return originalKill.call(process, pid, signal);
    };
    assert.throws(() => new FileSharingRepository(context.sharingStateDirectory, context.masterKey),
      rejects("sharing_storage_busy", 503));
    assert.equal(readFileSync(lockPath, "utf8"), replacement);
  } finally {
    process.kill = originalKill;
    if (existsSync(lockPath)) unlinkSync(lockPath);
    context.close();
  }
});
