import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { randomBytes } from "node:crypto";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const runsRoot = resolve(root, "output/playwright/system/runs");
const command = process.argv[2] ?? "";

function receiptPath(id) {
  if (!/^e2e-[a-z0-9-]+$/i.test(id)) throw new Error("invalid E2E run id");
  return resolve(runsRoot, id, "run.json");
}
function readJson(path) { return JSON.parse(readFileSync(path, "utf8")); }
function writeJson(path, value) {
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, `${JSON.stringify(value, null, 2)}\n`, { mode: 0o600 });
}
function resourceLogPath(id) { return resolve(runsRoot, id, "resources.jsonl"); }
function now() { return new Date().toISOString(); }
function listReceipts() {
  try {
    return readdirSync(runsRoot, { withFileTypes: true })
      .filter((entry) => entry.isDirectory() && /^e2e-[a-z0-9-]+$/i.test(entry.name))
      .flatMap((entry) => {
        try { return [readJson(receiptPath(entry.name))]; } catch { return []; }
      })
      .sort((left, right) => String(right.created_at).localeCompare(String(left.created_at)));
  } catch { return []; }
}

if (command === "start") {
  const plan = JSON.parse(readFileSync(0, "utf8"));
  const stamp = now().replace(/[-:.TZ]/g, "").slice(0, 14).toLowerCase();
  const id = `e2e-${stamp}-${randomBytes(4).toString("hex")}`;
  const receipt = {
    schema_version: "oc.e2e-run/1",
    run_id: id,
    action: plan.action,
    state: "running",
    created_at: now(),
    updated_at: now(),
    source_revision: process.env.OC_E2E_SOURCE_REVISION ?? "unknown",
    deployment_revision: process.env.OC_E2E_DEPLOYMENT_REVISION ?? "unknown",
    deployment: process.env.OC_E2E_DEPLOYMENT_CONTEXT
      ? JSON.parse(process.env.OC_E2E_DEPLOYMENT_CONTEXT) : null,
    actor: process.env.OC_E2E_PRINCIPAL_REF
      ? { ref: process.env.OC_E2E_PRINCIPAL_REF, kind: process.env.OC_E2E_PRINCIPAL_KIND ?? "unknown", id: process.env.OC_E2E_PRINCIPAL_ID ?? "unknown" }
      : { ref: "principal://isolated-fixture", kind: "isolated-fixture", id: "system-e2e" },
    capabilities: plan.capabilities ?? [],
    capability_titles: plan.capability_titles ?? {},
    direct_capabilities: plan.direct_capabilities ?? [],
    phases: plan.phases ?? [],
    data_policy: plan.data_policy,
    changed_paths: plan.changed_paths ?? [],
    reasons: plan.reasons ?? {},
    phase_results: [],
    created_resources: [],
    cleanup_plan: [],
    experience_links: [],
    evidence: { report: "output/playwright/system/report/index.html", founder_review: "output/playwright/system/founder-review.md" },
  };
  writeJson(receiptPath(id), receipt);
  process.stdout.write(`${JSON.stringify({ run_id: id, path: receiptPath(id), resource_log: resourceLogPath(id) })}\n`);
} else if (command === "phase") {
  const [id, target, result] = process.argv.slice(3);
  const path = receiptPath(id);
  const receipt = readJson(path);
  receipt.phase_results.push({ target, result, at: now() });
  receipt.updated_at = now();
  writeJson(path, receipt);
} else if (command === "finish") {
  const [id, result] = process.argv.slice(3);
  const path = receiptPath(id);
  const receipt = readJson(path);
  const passed = result === "passed";
  receipt.state = receipt.action === "review"
    ? (passed ? "awaiting_review" : "review_failed")
    : (passed ? "cleaned" : "failed");
  receipt.finished_at = now();
  receipt.updated_at = now();
  writeJson(path, receipt);
} else if (command === "status") {
  const id = process.argv[3];
  const values = id ? [readJson(receiptPath(id))] : listReceipts();
  process.stdout.write(`${JSON.stringify(values, null, 2)}\n`);
} else if (command === "ingest-resources") {
  const id = process.argv[3];
  const path = receiptPath(id);
  const receipt = readJson(path);
  const log = resourceLogPath(id);
  const seen = new Set((receipt.created_resources ?? []).map((item) => item.ref));
  if (existsSync(log)) {
    for (const line of readFileSync(log, "utf8").split("\n").filter(Boolean)) {
      const item = JSON.parse(line);
      if (!item || typeof item !== "object" || typeof item.ref !== "string" || typeof item.kind !== "string") {
        throw new Error(`run ${id} has an invalid owned-resource record`);
      }
      if (seen.has(item.ref)) {
        const current = receipt.created_resources.find((candidate) => candidate.ref === item.ref);
        if (item.experience_link && current && !current.experience_link) current.experience_link = item.experience_link;
        if (typeof item.experience_link === "string" && !receipt.experience_links.includes(item.experience_link)) {
          receipt.experience_links.push(item.experience_link);
        }
        continue;
      }
      // Only adapters explicitly implemented below may ever be invoked by cleanup.
      if (!new Set(["task", "runtime-session"]).has(item.kind)) {
        throw new Error(`run ${id} registered unsupported resource kind ${item.kind}`);
      }
      receipt.created_resources.push(item);
      receipt.cleanup_plan.push({ kind: item.kind, ref: item.ref, state: "pending" });
      if (typeof item.experience_link === "string") receipt.experience_links.push(item.experience_link);
      seen.add(item.ref);
    }
  }
  receipt.updated_at = now();
  writeJson(path, receipt);
  process.stdout.write(`${JSON.stringify({ run_id: id, resources: receipt.created_resources.length })}\n`);
} else if (command === "cleanup") {
  const id = process.argv[3];
  const path = receiptPath(id);
  const receipt = readJson(path);
  if (!["awaiting_review", "review_failed", "cleanup_failed"].includes(receipt.state)) {
    throw new Error(`run ${id} is not awaiting explicit cleanup`);
  }
  // External resources are deliberately not guessed from titles or prefixes.
  // The shell invokes an exact adapter first; this command only closes receipts
  // whose individual resources have reported a completed outcome.
  if ((receipt.cleanup_plan ?? []).length) {
    const pending = receipt.cleanup_plan.filter((item) => item.state !== "cleaned");
    if (!pending.length) {
      receipt.state = "cleaned";
      receipt.cleaned_at = now();
      receipt.updated_at = now();
      writeJson(path, receipt);
      process.stdout.write(`${JSON.stringify({ run_id: id, state: receipt.state })}\n`);
      process.exit(0);
    }
    receipt.state = "cleanup_failed";
    receipt.updated_at = now();
    writeJson(path, receipt);
    throw new Error(`run ${id} has ${receipt.cleanup_plan.length} owned resource(s), but no registered cleanup adapter is available`);
  }
  receipt.state = "cleaned";
  receipt.cleaned_at = now();
  receipt.updated_at = now();
  writeJson(path, receipt);
  process.stdout.write(`${JSON.stringify({ run_id: id, state: receipt.state })}\n`);
} else {
  throw new Error("usage: run-receipt.mjs start|phase|finish|status|ingest-resources|cleanup");
}
