import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

const [runId] = process.argv.slice(2);
const root = resolve(new URL("..", import.meta.url).pathname, "..");
const path = resolve(root, "output/playwright/system/runs", runId, "run.json");
const origin = process.env.OC_E2E_COCKPIT_ORIGIN;
const session = process.env.OC_E2E_SESSION_TOKEN;
if (!runId || !origin || !session) throw new Error("cleanup requires the bound Founder acceptance session");
const receipt = JSON.parse(readFileSync(path, "utf8"));
const resources = receipt.created_resources ?? [];
for (const resource of resources) {
  const item = receipt.cleanup_plan.find((candidate) => candidate.ref === resource.ref);
  if (!item || item.state === "cleaned") continue;
  let endpoint;
  let data;
  if (resource.kind === "task" && resource.project && resource.task_id) {
    endpoint = `/api/projects/${encodeURIComponent(resource.project)}/tasks`;
    data = { action: "archive", task_id: resource.task_id };
  } else if (resource.kind === "runtime-session") {
    const id = resource.ref.replace(/^omnigent-session:\/\//, "");
    endpoint = `/api/runtime/sessions/${encodeURIComponent(id)}/archive`;
    data = { archived: true };
  } else {
    throw new Error(`unsupported exact cleanup resource ${resource.kind}:${resource.ref}`);
  }
  const response = await fetch(new URL(endpoint, origin), {
    method: "POST",
    headers: { cookie: `oc_session=${session}`, "content-type": "application/json" },
    body: JSON.stringify(data), signal: AbortSignal.timeout(30_000),
  });
  if (!response.ok) throw new Error(`could not clean ${resource.kind} ${resource.ref} (${response.status})`);
  item.state = "cleaned";
  item.cleaned_at = new Date().toISOString();
}
receipt.updated_at = new Date().toISOString();
writeFileSync(path, `${JSON.stringify(receipt, null, 2)}\n`, { mode: 0o600 });
