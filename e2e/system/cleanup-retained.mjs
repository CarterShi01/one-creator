import { existsSync, readFileSync, rmSync, unlinkSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const repo = resolve(fileURLToPath(new URL("../..", import.meta.url)));
const recordPath = resolve(repo, "output/playwright/system/retained-fixture.json");
if (!existsSync(recordPath)) {
  console.log("No retained E2E fixture found.");
  process.exit(0);
}
const record = JSON.parse(readFileSync(recordPath, "utf8"));
const root = typeof record.root === "string" ? resolve(record.root) : "";
if (!/^\/tmp\/oc-system-e2e-[A-Za-z0-9]+$/.test(root)) {
  throw new Error("retained fixture record points outside the safe E2E temp-root pattern");
}
if (!existsSync(root)) {
  unlinkSync(recordPath);
  console.log("Retained E2E fixture was already absent; removed stale record.");
  process.exit(0);
}
rmSync(root, { recursive: true, force: true });
unlinkSync(recordPath);
console.log(`Removed retained E2E fixture: ${root}`);
