import assert from "node:assert/strict";
import { chmodSync, mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

import {
  createHomeBackup,
  readHomeBackup,
  restoreHomeBackup,
  verifyHomeBackup,
  writeHomeBackup,
} from "../dist/src/home/backup.js";
import { FileHomeRepository } from "../dist/src/home/file-store.js";
import { HomeService } from "../dist/src/home/service.js";
import { seedInstance } from "./fixtures.mjs";

test("official Home backup revokes sessions and restores only into new state", () => {
  const root = mkdtempSync(join(tmpdir(), "contextoctopus-home-backup-"));
  chmodSync(root, 0o700);
  try {
    const sourceDirectory = join(root, "source");
    const repository = new FileHomeRepository(sourceDirectory);
    const service = new HomeService(
      repository,
      () => Date.parse("2026-10-31T02:00:00.000Z"),
      (size) => Buffer.alloc(size, 7),
    );
    const signedIn = service.signIn({
      issuer: "https://api.workos.com/",
      subject: "backup-owner",
      email: "backup@example.test",
      displayName: "Backup Owner",
    }, 3600);
    seedInstance(repository, signedIn.account.id, {
      id: "private-backup-01",
      name: "Private backup fixture",
      placement: "local",
      cockpitPath: "/cockpit",
      version: "0.1.0",
    }, () => Date.parse("2026-10-31T02:00:00.000Z"));

    const backup = createHomeBackup(
      repository, () => Date.parse("2026-10-31T02:01:00.000Z"),
    );
    assert.equal(backup.source_revision, 2);
    assert.equal(backup.state.revision, 3);
    assert.equal(backup.state.sessions.length, 0);
    assert.equal(backup.state.accounts.length, 1);
    assert.equal(backup.state.instances.length, 1);

    const backupDirectory = join(root, "backups");
    mkdirSync(backupDirectory, { mode: 0o700 });
    const backupPath = join(backupDirectory, "home-backup.json");
    writeHomeBackup(backupPath, backup);
    if (process.platform !== "win32") assert.equal(statSync(backupPath).mode & 0o777, 0o600);
    assert.deepEqual(readHomeBackup(backupPath), backup);
    assert.throws(() => writeHomeBackup(backupPath, backup), /new absolute path/);

    const restoredDirectory = join(root, "restored");
    const restored = restoreHomeBackup(readHomeBackup(backupPath), restoredDirectory);
    assert.equal(restored.checksum, backup.state.checksum);
    const restoredService = new HomeService(new FileHomeRepository(restoredDirectory));
    assert.equal(restoredService.authenticate(signedIn.token), null);
    assert.equal(restoredService.home(signedIn.account.id, "preview").instances.length, 1);
    assert.throws(
      () => restoreHomeBackup(backup, restoredDirectory),
      /new empty state directory/,
    );

    const tampered = JSON.parse(readFileSync(backupPath, "utf8"));
    tampered.created_at = "2026-10-31T03:00:00.000Z";
    assert.throws(() => verifyHomeBackup(tampered), /checksum mismatch/);
    writeFileSync(backupPath, JSON.stringify(backup), { mode: 0o600 });
    if (process.platform !== "win32") {
      chmodSync(backupPath, 0o644);
      assert.throws(() => readHomeBackup(backupPath), /mode-0600/);
    }
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
