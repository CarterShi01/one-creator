import { existsSync, lstatSync, mkdirSync, readdirSync } from "node:fs";
import { isAbsolute } from "node:path";
import {
  createHomeBackup,
  readHomeBackup,
  restoreHomeBackup,
  writeHomeBackup,
} from "./backup.js";
import { FileHomeRepository } from "./file-store.js";

function option(name: string): string {
  const index = process.argv.indexOf(name);
  const value = index >= 0 ? process.argv[index + 1] : null;
  if (!value || value.startsWith("--")) throw new Error(`${name} is required`);
  return value;
}

function privateEmptyDirectory(path: string): void {
  if (!isAbsolute(path) || path === "/") throw new Error("restore state directory must be an absolute narrow path");
  if (!existsSync(path)) mkdirSync(path, { recursive: true, mode: 0o700 });
  const info = lstatSync(path);
  if (!info.isDirectory() || info.isSymbolicLink() || (info.mode & 0o777) !== 0o700
      || readdirSync(path).length !== 0) {
    throw new Error("restore state directory must be a new empty mode-0700 directory");
  }
}

function main(): void {
  const command = process.argv[2];
  if (command === "backup") {
    const stateDirectory = option("--state-dir");
    const output = option("--output");
    const backup = createHomeBackup(new FileHomeRepository(stateDirectory));
    writeHomeBackup(output, backup);
    console.log(JSON.stringify({
      schema: "contextoctopus.home-admin-receipt/1",
      operation: "backup",
      source_revision: backup.source_revision,
      state_revision: backup.state.revision,
      backup_checksum: backup.backup_checksum,
      output,
    }));
    return;
  }
  if (command === "verify") {
    const backup = readHomeBackup(option("--input"));
    console.log(JSON.stringify({
      schema: "contextoctopus.home-admin-receipt/1",
      operation: "verify",
      source_revision: backup.source_revision,
      state_revision: backup.state.revision,
      backup_checksum: backup.backup_checksum,
    }));
    return;
  }
  if (command === "restore") {
    if (!process.argv.includes("--apply")) throw new Error("restore requires --apply");
    const input = option("--input");
    const stateDirectory = option("--state-dir");
    const backup = readHomeBackup(input);
    privateEmptyDirectory(stateDirectory);
    const state = restoreHomeBackup(backup, stateDirectory);
    console.log(JSON.stringify({
      schema: "contextoctopus.home-admin-receipt/1",
      operation: "restore",
      source_revision: backup.source_revision,
      state_revision: state.revision,
      backup_checksum: backup.backup_checksum,
      state_directory: stateDirectory,
    }));
    return;
  }
  throw new Error("usage: home-admin backup|verify|restore [options]");
}

try {
  main();
} catch (error) {
  console.error(error instanceof Error ? error.message : "Home admin failed");
  process.exitCode = 1;
}
