import { createServer } from "node:http";
import { existsSync, mkdtempSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawn, spawnSync } from "node:child_process";
import { randomBytes } from "node:crypto";

function boundedInteger(name, fallback, minimum, maximum) {
  const value = Number.parseInt(process.env[name] ?? String(fallback), 10);
  if (!Number.isSafeInteger(value) || value < minimum || value > maximum) {
    throw new Error(`${name} must be an integer between ${minimum} and ${maximum}`);
  }
  return value;
}

const here = dirname(fileURLToPath(import.meta.url));
const repo = resolve(here, "../..");
const panel = join(repo, "cockpit/panel");
const webNext = join(repo, "cockpit/web-next");
const automationInterval = boundedInteger("OC_SYSTEM_E2E_AUTOMATION_INTERVAL_SECONDS", 600, 60, 600);
const automationConcurrency = boundedInteger("OC_SYSTEM_E2E_AUTOMATION_CONCURRENCY", 4, 1, 4);
const automationTurnDelayMs = boundedInteger("OC_SYSTEM_E2E_AUTOMATION_TURN_DELAY_MS", 60_000, 1_000, 120_000);
const reuseVerifiedBuild = process.env.OC_SYSTEM_E2E_REUSE_VERIFIED_BUILD === "1";
const retainFixture = process.env.OC_E2E_RETAIN_FIXTURE === "1";
const contractSessionSecret = process.env.OC_SYSTEM_E2E_ACCOUNT_SESSION_SECRET ?? "";
if (contractSessionSecret !== "synthetic-system-e2e-session-material-32-bytes") {
  throw new Error("isolated system E2E requires its exact synthetic Account session secret");
}
const retentionRecord = join(repo, "output/playwright/system/retained-fixture.json");
let retainedRoot = "";
try {
  const previous = JSON.parse(readFileSync(retentionRecord, "utf8"));
  retainedRoot = typeof previous.root === "string" ? resolve(previous.root) : "";
} catch {
  // No retained review fixture has been recorded.
}
if (retainedRoot && existsSync(retainedRoot)) {
  throw new Error(`retained E2E fixture exists; review and run ${"node e2e/system/cleanup-retained.mjs"} before starting another stack`);
}
for (const name of readdirSync(tmpdir())) {
  if (/^oc-system-e2e-[A-Za-z0-9]+$/.test(name)) {
    const candidate = join(tmpdir(), name);
    if (candidate !== retainedRoot && Date.now() - statSync(candidate).mtimeMs > 60 * 60 * 1000) {
      rmSync(candidate, { recursive: true, force: true });
    }
  }
}
const fixtureRoot = mkdtempSync(join(tmpdir(), "oc-system-e2e-"));
const fixtureHome = join(fixtureRoot, "home");
mkdirSync(fixtureHome, { recursive: true });
if (retainFixture) {
  mkdirSync(dirname(retentionRecord), { recursive: true });
  writeFileSync(retentionRecord, `${JSON.stringify({
    schema_version: "oc.system-e2e-retained-fixture/1",
    root: fixtureRoot,
    created_at: new Date().toISOString(),
    cleanup: "node e2e/system/cleanup-retained.mjs",
  }, null, 2)}\n`, { mode: 0o600 });
}
const handToken = randomBytes(32).toString("base64url");

const ports = {
  provider: Number.parseInt(process.env.OC_SYSTEM_E2E_PROVIDER_PORT ?? "5391", 10),
  app: Number.parseInt(process.env.OC_SYSTEM_E2E_APP_PORT ?? "5392", 10),
  panel: Number.parseInt(process.env.OC_SYSTEM_E2E_PANEL_PORT ?? "5393", 10),
  web: Number.parseInt(process.env.OC_SYSTEM_E2E_WEB_PORT ?? "5394", 10),
  prefect: Number.parseInt(process.env.OC_SYSTEM_E2E_PREFECT_PORT ?? "5395", 10),
};
const stackStartupTimeoutMs = Number.parseInt(
  process.env.OC_SYSTEM_E2E_STARTUP_TIMEOUT_MS ?? "600000",
  10,
);
if (!Number.isSafeInteger(stackStartupTimeoutMs)
    || stackStartupTimeoutMs < 120_000
    || stackStartupTimeoutMs > 600_000) {
  throw new Error("OC_SYSTEM_E2E_STARTUP_TIMEOUT_MS must be an integer between 120000 and 600000");
}
// Building the two frontends happens before Prefect starts. Reserve at most
// half of the bounded stack budget for a fresh Prefect SQLite migration. This
// keeps infrastructure cold starts independent from Journey assertion SLAs.
const prefectStartupTimeoutMs = boundedInteger("OC_SYSTEM_E2E_PREFECT_STARTUP_TIMEOUT_MS",
  Math.min(300_000, Math.max(90_000, Math.floor(stackStartupTimeoutMs / 2))), 45_000, 300_000);
const serviceStartupTimeoutMs = boundedInteger("OC_SYSTEM_E2E_SERVICE_STARTUP_TIMEOUT_MS",
  Math.min(120_000, Math.max(45_000, Math.floor(stackStartupTimeoutMs / 5))), 45_000, 300_000);
const children = [];
const processTails = new Map();
const expectedExits = new WeakSet();
const detachedProcesses = new WeakSet();
let stopping = false;
let automationProcess;
let automationAdmissionTrigger = () => {};

function writeDiagnostics(exitCode) {
  const output = join(repo, "output/playwright/system");
  mkdirSync(output, { recursive: true });
  writeFileSync(join(output, "stack-process-tail.json"), `${JSON.stringify({
    captured_at: new Date().toISOString(),
    exit_code: exitCode,
    content_provider_evidence: "fake-openviking-http-contract-not-live",
    processes: Object.fromEntries([...processTails].map(([name, tail]) => [name, tail.slice(-80)])),
  }, null, 2)}\n`, { mode: 0o600 });
}

function safeEnvironment(extra = {}) {
  const allowed = ["PATH", "LANG", "LC_ALL", "TZ", "TERM", "TMPDIR"];
  const env = Object.fromEntries(allowed.flatMap((key) => process.env[key] ? [[key, process.env[key]]] : []));
  return {
    ...env,
    HOME: fixtureHome,
    XDG_CONFIG_HOME: join(fixtureHome, ".config"),
    XDG_CACHE_HOME: join(fixtureHome, ".cache"),
    ...extra,
  };
}

function checked(command, args, options = {}) {
  const result = spawnSync(command, args, {
    cwd: options.cwd ?? repo,
    env: options.env ?? safeEnvironment(),
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  });
  if (result.status !== 0) {
    const detail = `${result.stdout ?? ""}\n${result.stderr ?? ""}`.trim().slice(-4000);
    throw new Error(`${command} failed (${result.status}): ${detail}`);
  }
}

function materializedSource(sourceId) {
  const result = spawnSync(join(repo, ".venv/bin/python"), [
    join(repo, "ops/source_manager.py"), "path", "--environment", "core", "--id", sourceId,
  ], {
    cwd: repo,
    env: safeEnvironment(),
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  });
  if (result.status !== 0) {
    const detail = `${result.stdout ?? ""}\n${result.stderr ?? ""}`.trim().slice(-4000);
    throw new Error(`could not materialize ${sourceId} source (${result.status}): ${detail}`);
  }
  const source = resolve(String(result.stdout ?? "").trim());
  // Patched locks resolve to a marked materialization; patch-free locks
  // resolve to the exact clean Git checkout already validated by the source
  // manager. Both are authoritative deployment inputs.
  if (!existsSync(join(source, ".oc-source.json")) && !existsSync(join(source, ".git"))) {
    throw new Error(`${sourceId} source is not managed by its source lock: ${source}`);
  }
  return source;
}

const contextureSource = materializedSource("contexture");

function terminateProcess(child, signal = "SIGTERM") {
  if (!child || child.exitCode != null || child.pid == null) return;
  expectedExits.add(child);
  try {
    if (detachedProcesses.has(child)) process.kill(-child.pid, signal);
    else child.kill(signal);
  } catch {
    // The process may have exited between the state check and the signal.
  }
}

function start(name, command, args, { cwd, env, detached = false }) {
  const child = spawn(command, args, {
    cwd,
    env,
    detached,
    stdio: ["ignore", "pipe", "pipe"],
  });
  const tail = [];
  if (detached) detachedProcesses.add(child);
  processTails.set(name, tail);
  const remember = (chunk) => {
    for (const line of String(chunk).split(/\r?\n/).filter(Boolean)) {
      tail.push(line.replace(/(authorization|cookie|token|password)[=: ]+\S+/gi, "$1=[redacted]"));
      if (tail.length > 80) tail.shift();
    }
  };
  child.stdout.on("data", remember);
  child.stderr.on("data", remember);
  child.once("exit", (code, signal) => {
    if (!stopping && !expectedExits.has(child)) {
      process.stderr.write(`[system-e2e] ${name} exited (${code ?? signal})\n${tail.join("\n")}\n`);
      void stop(1);
    }
  });
  children.push({ name, child });
  return child;
}

function runAutomationTurn(session, appBase) {
  if (session.turn_started) return;
  const project = String(session.labels?.["oc.project"] ?? "");
  const task = String(session.labels?.["oc.task"] ?? "");
  if (session.labels?.["oc.origin"] !== "automation" || !project || !/^\d+$/.test(task)) return;
  session.turn_started = true;
  const name = `Synthetic Agent ${session.id}`;
  const child = spawn(join(repo, ".venv/bin/python"), [
    join(here, "agent_turn.py"), "--app", appBase, "--project", project, "--task", task,
  ], {
    cwd: repo,
    env: safeEnvironment({
      PYTHONPATH: `${repo}:${contextureSource}`,
      OC_TOKEN: handToken,
    }),
    detached: false,
    stdio: ["ignore", "pipe", "pipe"],
  });
  const tail = [];
  processTails.set(name, tail);
  const markPublished = () => {
    if (session.evidence_published) return;
    session.evidence_published = true;
    const stamp = Math.floor(Date.now() / 1000);
    session.status = "idle";
    session.updated_at = stamp;
    session.usage_by_model = { "contract-agent": { input_tokens: 64, output_tokens: 96, total_tokens: 160, total_cost_usd: 0 } };
    session.total_cost_usd = 0;
    session.items.push({
      id: `item_${session.items.length + 1}`,
      type: "message",
      data: { role: "assistant", content: [{ type: "output_text", text: "Task evidence published through OC MCP." }] },
    });
  };
  const remember = (chunk) => {
    if (String(chunk).includes("OC_E2E_EVIDENCE_PUBLISHED")) markPublished();
    for (const line of String(chunk).split(/\r?\n/).filter(Boolean)) {
      tail.push(line.replace(/(authorization|cookie|token|password)[=: ]+\S+/gi, "$1=[redacted]"));
      if (tail.length > 80) tail.shift();
    }
  };
  child.stdout.on("data", remember);
  child.stderr.on("data", remember);
  child.once("exit", (code, signal) => {
    if (stopping) return;
    const stamp = Math.floor(Date.now() / 1000);
    if (code === 0) {
      markPublished();
      // No later contract Journey needs the recurring automation deployments.
      // Stop their whole process group after the real Attempt has succeeded so
      // maintenance flow subprocesses cannot starve the remaining UI checks.
      terminateProcess(automationProcess);
      return;
    }
    session.status = "failed";
    session.updated_at = stamp;
    tail.push(`synthetic Agent exited (${code ?? signal})`);
  });
  children.push({ name, child });
}

function runResidentCapture(appBase, runId) {
  return new Promise((resolveAction, rejectAction) => {
    const name = "Resident approved MCP capture";
    const child = spawn(join(repo, ".venv/bin/python"), [
      join(here, "resident_capture.py"), "--app", appBase, "--run-id", runId,
    ], {
      cwd: repo,
      env: safeEnvironment({
        PYTHONPATH: `${repo}:${contextureSource}`,
        OC_TOKEN: handToken,
      }),
      detached: false,
      stdio: ["ignore", "pipe", "pipe"],
    });
    const tail = [];
    const stdout = [];
    processTails.set(name, tail);
    const remember = (chunk) => {
      for (const line of String(chunk).split(/\r?\n/).filter(Boolean)) {
        tail.push(line.replace(/(authorization|cookie|token|password)[=: ]+\S+/gi, "$1=[redacted]"));
        if (tail.length > 80) tail.shift();
      }
    };
    child.stdout.on("data", (chunk) => { stdout.push(String(chunk)); remember(chunk); });
    child.stderr.on("data", remember);
    child.once("exit", (code, signal) => {
      if (code !== 0) {
        rejectAction(new Error(`Resident capture exited (${code ?? signal}): ${tail.slice(-8).join(" | ")}`));
        return;
      }
      try {
        const lines = stdout.join("").split(/\r?\n/).filter(Boolean);
        resolveAction(JSON.parse(lines.at(-1) ?? "{}"));
      } catch (error) {
        rejectAction(new Error(`Resident capture returned an invalid receipt: ${String(error.message ?? error)}`));
      }
    });
    children.push({ name, child });
  });
}

function runResidentGoal(appBase, runId) {
  return new Promise((resolveAction, rejectAction) => {
    const name = "Resident approved Goal write";
    const child = spawn(join(repo, ".venv/bin/python"), [
      join(here, "resident_goal.py"), "--app", appBase, "--run-id", runId,
    ], {
      cwd: repo,
      env: safeEnvironment({
        PYTHONPATH: `${repo}:${contextureSource}`,
        OC_TOKEN: handToken,
      }),
      detached: false,
      stdio: ["ignore", "pipe", "pipe"],
    });
    const tail = [];
    const stdout = [];
    processTails.set(name, tail);
    const remember = (chunk) => {
      for (const line of String(chunk).split(/\r?\n/).filter(Boolean)) {
        tail.push(line.replace(/(authorization|cookie|token|password)[=: ]+\S+/gi, "$1=[redacted]"));
        if (tail.length > 80) tail.shift();
      }
    };
    child.stdout.on("data", (chunk) => { stdout.push(String(chunk)); remember(chunk); });
    child.stderr.on("data", remember);
    child.once("exit", (code, signal) => {
      if (code !== 0) {
        rejectAction(new Error(`Resident Goal write exited (${code ?? signal}): ${tail.slice(-8).join(" | ")}`));
        return;
      }
      try {
        const lines = stdout.join("").split(/\r?\n/).filter(Boolean);
        resolveAction(JSON.parse(lines.at(-1) ?? "{}"));
      } catch (error) {
        rejectAction(new Error(`Resident Goal write returned an invalid receipt: ${String(error.message ?? error)}`));
      }
    });
    children.push({ name, child });
  });
}

async function captureResidentReceipt(appBase, runId) {
  let failure;
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    try {
      return await runResidentCapture(appBase, runId);
    } catch (error) {
      failure = error;
      if (attempt < 3) await new Promise((done) => setTimeout(done, attempt * 500));
    }
  }
  throw failure;
}

function runInformationTurn(eventId, appBase) {
  const name = `Information Officer ${eventId}`;
  const child = spawn(join(repo, ".venv/bin/python"), [
    join(here, "information_turn.py"), "--app", appBase, "--event-id", eventId,
  ], {
    cwd: repo,
    env: safeEnvironment({
      PYTHONPATH: `${repo}:${contextureSource}`,
      OC_TOKEN: handToken,
    }),
    detached: false,
    stdio: ["ignore", "pipe", "pipe"],
  });
  const tail = [];
  processTails.set(name, tail);
  const remember = (chunk) => {
    for (const line of String(chunk).split(/\r?\n/).filter(Boolean)) {
      tail.push(line.replace(/(authorization|cookie|token|password)[=: ]+\S+/gi, "$1=[redacted]"));
      if (tail.length > 80) tail.shift();
    }
  };
  child.stdout.on("data", remember);
  child.stderr.on("data", remember);
  child.once("exit", (code, signal) => {
    if (code !== 0 && !stopping) tail.push(`Information Officer exited (${code ?? signal})`);
  });
  children.push({ name, child });
}

async function waitFor(url, name, child, timeoutMs = serviceStartupTimeoutMs) {
  const startedAt = Date.now();
  const deadline = startedAt + timeoutMs;
  let nextProgressAt = startedAt + 30_000;
  while (Date.now() < deadline) {
    if (child?.exitCode != null) throw new Error(`${name} exited before health check`);
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout(1000) });
      if (response.ok) return;
    } catch {
      // Startup is expected to refuse connections until the dependency is ready.
    }
    if (Date.now() >= nextProgressAt) {
      const elapsedSeconds = Math.floor((Date.now() - startedAt) / 1000);
      process.stdout.write(`[system-e2e] waiting for ${name} health (${elapsedSeconds}s)\n`);
      nextProgressAt += 30_000;
    }
    await new Promise((done) => setTimeout(done, 100));
  }
  throw new Error(`${name} did not become ready at ${url}`);
}

async function startContentFixture() {
  // One HTTP authority, just like the external Provider wire below. No SDK
  // mock, local body mirror, real credentials or fallback to a live endpoint.
  const child = start("Fake OpenViking (contract only)", join(repo, ".venv/bin/python"), [
    join(here, "openviking_fixture.py"),
  ], { cwd: repo, env: safeEnvironment({ PYTHONPATH: repo }) });
  const receipt = await new Promise((done, reject) => {
    let pending = "";
    const finish = (error, value) => {
      clearTimeout(timer);
      child.stdout.off("data", onData);
      child.off("error", onError);
      child.off("exit", onExit);
      if (error) reject(error);
      else done(value);
    };
    const onError = () => finish(new Error("OpenViking protocol fixture failed to start"));
    const onExit = () => finish(new Error("OpenViking protocol fixture exited before readiness"));
    const onData = (chunk) => {
      pending += String(chunk);
      if (pending.length > 8192) return finish(new Error("Invalid OpenViking fixture receipt size"));
      const end = pending.indexOf("\n");
      if (end < 0) return;
      try { finish(null, JSON.parse(pending.slice(0, end))); }
      catch { finish(new Error("Invalid OpenViking fixture receipt")); }
    };
    const timer = setTimeout(() => finish(new Error("OpenViking protocol fixture startup timed out")), 15_000);
    child.stdout.on("data", onData);
    child.once("error", onError);
    child.once("exit", onExit);
  });
  if (receipt.fixture !== "fake-openviking-http-contract-not-live"
      || !/^http:\/\/127\.0\.0\.1:\d+$/.test(receipt.endpoint ?? "")
      || receipt.root_uri !== "viking://resources/oc-content"
      || receipt.api_key !== "isolated-test-key-not-a-secret") {
    throw new Error("Unexpected OpenViking protocol fixture identity");
  }
  await waitFor(`${receipt.endpoint}/api/v1/fs/stat?uri=${encodeURIComponent("viking://resources")}`,
    "Fake OpenViking (contract only)", child);
  process.stdout.write("[system-e2e] OpenViking HTTP protocol double: NOT real OV/live evidence\n");
  return {
    OC_CONTENT_PROVIDER: "openviking",
    OC_OPENVIKING_URL: receipt.endpoint,
    OC_OPENVIKING_API_KEY: receipt.api_key,
    OC_OPENVIKING_ROOT_URI: receipt.root_uri,
    OC_OPENVIKING_COORDINATION_DIR: join(fixtureRoot, "providers/openviking/coordination"),
  };
}

function kanboardWire() {
  let nextProject = 2;
  let nextColumn = 5;
  let nextTask = 9002;
  let nextLink = 1;
  let revision = 2;
  const informationTurns = new Set();
  // Knowledge-promotion review begins after an agent has completed a real
  // Root Task. Keep that prerequisite in the same Kanboard authority used by
  // the browser journey; only the Founder decision is performed by the test.
  const projects = [{ id: "1", name: "system-e2e/_work" }];
  const columns = ["Backlog", "Work in progress", "Blocked", "Done"].map((title, index) => ({
    id: String(index + 1), project_id: "1", title,
  }));
  const tasks = [{
    id: "9001",
    project_id: "1",
    column_id: "4",
    swimlane_id: "1",
    title: "系统 E2E：研究来源核验规则",
    description: "Root Task 已形成 findings，等待 Founder 审核是否沉淀为项目知识。",
    is_active: "1",
    date_modification: "1",
  }];
  const metadata = new Map();
  const links = [];
  const methods = [];
  const informationSessions = new Map();
  const automationSessions = new Map();
  const residentRuns = new Map();
  const scheduleJobs = new Map();
  const scheduleRuns = new Map();
  let nextResidentRun = 1;
  let nextExecutionContextRun = 1;
  let nextAutomationSession = 1;
  let nextScheduleJob = 1;

  const nextScheduleAt = () => new Date(Date.now() + 60 * 60 * 1000).toISOString();
  const scheduleEnvelope = (response, status, result) => {
    response.writeHead(status, { "content-type": "application/json" });
    response.end(JSON.stringify({ ok: status < 400, ...(status < 400 ? { result } : { error: result }) }));
  };

  const residentEvent = (run, event, payload) => {
    const event_id = `event_${run.events.length + 1}`;
    const value = { event_id, event, payload };
    run.events.push(value);
    if (run.stream && !run.stream.writableEnded) run.stream.write(`data: ${JSON.stringify(value)}\n\n`);
    run.last_event_id = event_id;
  };
  const finishResident = (run, status, responseText) => {
    run.status = status;
    residentEvent(run, status === "completed" ? "run.completed" : "run.cancelled", responseText ? { output: responseText } : {});
    const session = informationSessions.get(run.session_id);
    if (session && responseText) {
      session.messages.push({ id: `assistant_${run.run_id}`, role: "assistant", content: responseText });
      session.preview = responseText;
      session.updated_at = Date.now();
    }
    if (run.stream && !run.stream.writableEnded) run.stream.end();
  };

  const taskView = (task) => {
    const column = columns.find((item) => item.id === task.column_id);
    return { ...task, column_name: column?.title ?? "" };
  };
  const resultFor = (method, params) => {
    methods.push(method);
    if (method === "getAllProjects") return projects.map((item) => ({ ...item }));
    if (method === "createProject") {
      const row = { id: String(nextProject++), name: String(params.name ?? "") };
      projects.push(row);
      return Number(row.id);
    }
    if (method === "getProjectById") return projects.find((item) => Number(item.id) === Number(params.project_id)) ?? false;
    if (method === "getColumns") return columns.filter((item) => Number(item.project_id) === Number(params.project_id)).map((item) => ({ ...item }));
    if (method === "addColumn") {
      const row = { id: String(nextColumn++), project_id: String(params.project_id), title: String(params.title ?? "") };
      columns.push(row);
      return Number(row.id);
    }
    if (method === "getAllTasks") return tasks
      .filter((item) => Number(item.project_id) === Number(params.project_id)
        && (Number(params.status_id) === 0 ? item.is_active === "0" : item.is_active === "1"))
      .map(taskView);
    if (method === "getTask") {
      const found = tasks.find((item) => Number(item.id) === Number(params.task_id));
      return found ? taskView(found) : false;
    }
    if (method === "getTaskMetadata") return { ...(metadata.get(String(params.task_id)) ?? {}) };
    if (method === "saveTaskMetadata") {
      const taskId = String(params.task_id);
      const values = { ...(metadata.get(taskId) ?? {}), ...(params.values ?? {}) };
      metadata.set(taskId, values);
      if (values.oc_execution_mode === "automatic" && values.oc_materials_committed === "1") {
        automationAdmissionTrigger();
      }
      return true;
    }
    if (method === "getAllTaskLinks") return links
      .filter((item) => item.owner_task_id === String(params.task_id))
      .map(({ owner_task_id: _owner, ...item }) => ({ ...item }));
    if (method === "createTaskLink") {
      links.push({ id: String(nextLink++), owner_task_id: String(params.task_id), task_id: String(params.opposite_task_id), label: "is blocked by" });
      return true;
    }
    if (method === "removeTaskLink") {
      const index = links.findIndex((item) => Number(item.id) === Number(params.task_link_id));
      if (index < 0) return false;
      links.splice(index, 1);
      return true;
    }
    if (method === "createTask") {
      const row = {
        id: String(nextTask++),
        project_id: String(params.project_id),
        column_id: String(params.column_id),
        swimlane_id: "1",
        title: String(params.title ?? ""),
        description: String(params.description ?? ""),
        is_active: "1",
        date_modification: String(revision++),
      };
      tasks.push(row);
      return Number(row.id);
    }
    if (method === "updateTask") {
      const found = tasks.find((item) => Number(item.id) === Number(params.id));
      if (!found) return false;
      if (params.title != null) found.title = String(params.title);
      if (params.description != null) found.description = String(params.description);
      found.date_modification = String(revision++);
      return true;
    }
    if (method === "moveTaskPosition") {
      const found = tasks.find((item) => Number(item.id) === Number(params.task_id));
      if (!found) return false;
      found.column_id = String(params.column_id);
      found.date_modification = String(revision++);
      return true;
    }
    if (method === "closeTask") {
      const found = tasks.find((item) => Number(item.id) === Number(params.task_id));
      if (!found) return false;
      found.is_active = "0";
      found.date_modification = String(revision++);
      return true;
    }
    if (method === "createComment") return 1;
    throw new Error(`unexpected Kanboard method: ${method}`);
  };

  const server = createServer(async (request, response) => {
    if (request.method === "POST" && request.url === "/__e2e/shutdown") {
      response.writeHead(202, { "content-type": "application/json" });
      response.end(JSON.stringify({ ok: true }));
      setTimeout(() => void stop(0), 20);
      return;
    }
    if (request.method === "GET" && request.url === "/__e2e/state") {
      const visible = tasks.map((task) => ({
        id: task.id,
        title: task.title,
        active: task.is_active === "1",
        column: columns.find((item) => item.id === task.column_id)?.title ?? "",
        metadata: { ...(metadata.get(task.id) ?? {}) },
      }));
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify({ tasks: visible, methods }));
      return;
    }
    if (request.method === "GET" && request.url === "/__e2e/processes") {
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify(Object.fromEntries([...processTails].map(([name, tail]) => [name, tail.slice(-40)]))));
      return;
    }
    const requestUrl = new URL(request.url ?? "/", "http://127.0.0.1");
    const jsonBody = async () => {
      const chunks = [];
      for await (const chunk of request) chunks.push(chunk);
      return JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}");
    };
    if (requestUrl.pathname.startsWith("/v1/schedules")) {
      if (request.headers.authorization !== "Bearer synthetic-schedule-wire-key") {
        scheduleEnvelope(response, 401, { code: "unauthorized", message: "invalid schedule provider credential" });
        return;
      }
      if (requestUrl.pathname === "/v1/schedules/status" && request.method === "GET") {
        scheduleEnvelope(response, 200, {
          provider: "hermes-cron", instance_id: "cron-hermes-system-e2e",
          lifecycle: "persistent", timezone: "Asia/Shanghai",
          ticker: { alive: true, last_tick_at: Math.floor(Date.now() / 1000) },
          running_here: {},
        });
        return;
      }
      if (requestUrl.pathname === "/v1/schedules" && request.method === "GET") {
        scheduleEnvelope(response, 200, [...scheduleJobs.values()]);
        return;
      }
      if (requestUrl.pathname === "/v1/schedules" && request.method === "POST") {
        const body = await jsonBody();
        const id = `system-e2e-cron-${String(nextScheduleJob++).padStart(2, "0")}`;
        const job = {
          id, name: String(body.name ?? id), prompt: String(body.prompt ?? ""),
          schedule: String(body.schedule ?? ""), schedule_display: String(body.schedule ?? ""),
          enabled: true, state: "idle", next_run_at: nextScheduleAt(),
          last_run_at: null, last_status: null, last_error: null,
          profile: "oc-cockpit", model: body.model || null,
          provider: body.provider || "contract-wire", deliver: body.deliver || "local",
          skills: Array.isArray(body.skills) ? body.skills : [], no_agent: false,
        };
        scheduleJobs.set(id, job);
        scheduleRuns.set(id, []);
        scheduleEnvelope(response, 201, job);
        return;
      }
      const scheduleOutput = /^\/v1\/schedules\/([^/]+)\/outputs\/([^/]+)$/.exec(requestUrl.pathname);
      if (scheduleOutput && request.method === "GET") {
        const jobId = decodeURIComponent(scheduleOutput[1]);
        const filename = decodeURIComponent(scheduleOutput[2]);
        const run = (scheduleRuns.get(jobId) ?? []).find((item) => item.filename === filename);
        if (!run) scheduleEnvelope(response, 404, { code: "not-found", message: "schedule output not found" });
        else scheduleEnvelope(response, 200, { job_id: jobId, filename, content: run.content, snippet: run.snippet, usage: run.usage });
        return;
      }
      const scheduleHistory = /^\/v1\/schedules\/([^/]+)\/runs$/.exec(requestUrl.pathname);
      if (scheduleHistory && request.method === "GET") {
        const jobId = decodeURIComponent(scheduleHistory[1]);
        if (!scheduleJobs.has(jobId)) {
          scheduleEnvelope(response, 404, { code: "not-found", message: "schedule job not found" });
          return;
        }
        const allRuns = scheduleRuns.get(jobId) ?? [];
        const offset = Math.max(0, Number(requestUrl.searchParams.get("offset") ?? 0));
        const limit = Math.max(1, Number(requestUrl.searchParams.get("limit") ?? 50));
        scheduleEnvelope(response, 200, {
          job_id: jobId,
          runs: allRuns.slice(offset, offset + limit).map(({ content: _content, snippet: _snippet, ...entry }) => entry),
          total: allRuns.length,
          offset,
        });
        return;
      }
      const scheduleAction = /^\/v1\/schedules\/([^/]+)\/(pause|resume|run)$/.exec(requestUrl.pathname);
      if (scheduleAction && request.method === "POST") {
        await jsonBody();
        const jobId = decodeURIComponent(scheduleAction[1]);
        const operation = scheduleAction[2];
        const job = scheduleJobs.get(jobId);
        if (!job) {
          scheduleEnvelope(response, 404, { code: "not-found", message: "schedule job not found" });
          return;
        }
        if (operation === "pause") {
          Object.assign(job, { enabled: false, state: "disabled", next_run_at: null });
          scheduleEnvelope(response, 200, job);
          return;
        }
        if (operation === "resume") {
          Object.assign(job, { enabled: true, state: "idle", next_run_at: nextScheduleAt() });
          scheduleEnvelope(response, 200, job);
          return;
        }
        const now = new Date();
        const filename = `run-${String((scheduleRuns.get(jobId) ?? []).length + 1).padStart(2, "0")}.md`;
        const content = "# Cron Hermes 运行结果\n\n**Model:** contract-wire\n**Provider:** system-e2e\n**Total tokens:** 128\n\n## Response\n\n定时任务已在独立 Cron Session 中完成，并保留了可按需读取的运行产物。\n";
        const run = {
          filename, size: Buffer.byteLength(content), modified: now.getTime() / 1000,
          usage: { model: "contract-wire", provider: "system-e2e", total_tokens: 128, duration_seconds: 1.25 },
          content, snippet: "定时任务已在独立 Cron Session 中完成。",
        };
        scheduleRuns.get(jobId).unshift(run);
        Object.assign(job, {
          state: "idle", last_run_at: now.toISOString(), last_status: "completed",
          next_run_at: nextScheduleAt(), last_session_ref: `omnigent-session://cron-${jobId}-01`,
        });
        scheduleEnvelope(response, 200, { status: "running", job_id: jobId });
        return;
      }
      const scheduleJob = /^\/v1\/schedules\/([^/]+)$/.exec(requestUrl.pathname);
      if (scheduleJob) {
        const jobId = decodeURIComponent(scheduleJob[1]);
        const job = scheduleJobs.get(jobId);
        if (!job) {
          scheduleEnvelope(response, 404, { code: "not-found", message: "schedule job not found" });
          return;
        }
        if (request.method === "GET") {
          scheduleEnvelope(response, 200, job);
          return;
        }
        if (request.method === "PATCH") {
          const body = await jsonBody();
          Object.assign(job, body.updates ?? {});
          job.schedule_display = job.schedule;
          job.next_run_at = job.enabled ? nextScheduleAt() : null;
          scheduleEnvelope(response, 200, job);
          return;
        }
        if (request.method === "DELETE") {
          scheduleJobs.delete(jobId);
          scheduleEnvelope(response, 200, { deleted: true, id: jobId });
          return;
        }
      }
      scheduleEnvelope(response, 404, { code: "not-found", message: "unknown schedule provider route" });
      return;
    }
    if (requestUrl.pathname === "/open-apis/auth/v3/tenant_access_token/internal" && request.method === "POST") {
      await jsonBody();
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify({ code: 0, tenant_access_token: "synthetic-platform-token", expire: 7200 }));
      return;
    }
    if (requestUrl.pathname.startsWith("/open-apis/im/v1/messages") && request.method === "POST") {
      await jsonBody();
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify({ code: 0, data: { message_id: "om_system_e2e_delivered" } }));
      return;
    }
    if (requestUrl.pathname === "/health" && request.method === "GET") {
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify({ status: "ok" }));
      return;
    }
    if (requestUrl.pathname === "/v1/agents" && request.method === "GET") {
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify({ data: [
        { id: "system-e2e-pi", name: "System E2E Pi", harness: "pi" },
      ] }));
      return;
    }
    if (requestUrl.pathname === "/v1/hosts" && request.method === "GET") {
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify({ hosts: [
        { host_id: "system-e2e-host", name: "System E2E Host", status: "online", online: true, configured_harnesses: { pi: true } },
      ] }));
      return;
    }
    if (requestUrl.pathname === "/v1/hosts/system-e2e-host" && request.method === "GET") {
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify(
        { host_id: "system-e2e-host", name: "System E2E Host", status: "online", online: true, configured_harnesses: { pi: true } },
      ));
      return;
    }
    if (requestUrl.pathname === "/v1/harnesses" && request.method === "GET") {
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify({ data: [
        { id: "pi", label: "Pi", capabilities: { integration_mode: "native", elicitation: "supported", resume: "supported", auth: "provider", interrupt: true, subagents: true } },
      ] }));
      return;
    }
    if (requestUrl.pathname === "/v1/sessions" && request.method === "GET") {
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify({ data: [...automationSessions.values()].map(({ items: _items, ...session }) => session), has_more: false }));
      return;
    }
    if (requestUrl.pathname === "/v1/sessions" && request.method === "POST") {
      const body = await jsonBody();
      const stamp = Math.floor(Date.now() / 1000);
      const id = `session_automation_${String(nextAutomationSession++).padStart(2, "0")}`;
      const session = {
        id, title: String(body.title ?? "Automatic Task"), status: "running",
        agent_id: String(body.agent_id ?? ""), agent_name: "System E2E Pi",
        harness: "pi", host_id: String(body.host_id ?? "system-e2e-host"),
        runner_id: "system-e2e-pi", runner_online: true, host_online: true,
        archived: false, workspace: String(body.workspace ?? ""), labels: body.labels ?? {},
        pending_elicitations: [], created_at: stamp, updated_at: stamp,
        usage_by_model: {}, total_cost_usd: 0, items: [],
      };
      automationSessions.set(id, session);
      response.writeHead(201, { "content-type": "application/json" });
      response.end(JSON.stringify((({ items: _items, ...visible }) => visible)(session)));
      return;
    }
    const automationItems = /^\/v1\/sessions\/([^/]+)\/items$/.exec(requestUrl.pathname);
    if (automationItems && request.method === "GET") {
      const session = automationSessions.get(decodeURIComponent(automationItems[1]));
      response.writeHead(session ? 200 : 404, { "content-type": "application/json" });
      response.end(JSON.stringify(session ? { data: [...session.items].reverse(), has_more: false } : { error: "not_found" }));
      return;
    }
    const automationEvents = /^\/v1\/sessions\/([^/]+)\/events$/.exec(requestUrl.pathname);
    if (automationEvents && request.method === "POST") {
      const session = automationSessions.get(decodeURIComponent(automationEvents[1]));
      if (!session) {
        response.writeHead(404, { "content-type": "application/json" });
        response.end(JSON.stringify({ error: "not_found" }));
        return;
      }
      const body = await jsonBody();
      session.items.push({ id: `item_${session.items.length + 1}`, type: String(body.type ?? "message"), data: body.data ?? {} });
      session.updated_at = Math.floor(Date.now() / 1000);
      response.writeHead(202, { "content-type": "application/json" });
      response.end(JSON.stringify({ ok: true, session_id: session.id }));
      // Keep the synthetic Agent turn asynchronous long enough for J04 to
      // exercise the Founder takeover/return CAS path against the same live
      // Attempt. Production Agents are asynchronous too; immediate completion
      // made this contract race its own control assertion.
      if (body?.data?.role === "user") setTimeout(
        () => runAutomationTurn(session, `http://127.0.0.1:${ports.app}`),
        automationTurnDelayMs,
      );
      return;
    }
    const automationSession = /^\/v1\/sessions\/([^/]+)$/.exec(requestUrl.pathname);
    if (automationSession && request.method === "GET") {
      const session = automationSessions.get(decodeURIComponent(automationSession[1]));
      response.writeHead(session ? 200 : 404, { "content-type": "application/json" });
      response.end(JSON.stringify(session ? (({ items: _items, ...visible }) => visible)(session) : { error: "not_found" }));
      return;
    }
    if (requestUrl.pathname === "/information/identity" && request.method === "GET") {
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify({
        engine: "hermes", instance_id: "information", resource_kind: "information",
        api_only: true, role: "info-interaction-officer",
        tool_plane: { "oc-app": { status: "ready" }, web: { status: "ready" } },
      }));
      return;
    }
    const informationMessages = /^\/api\/sessions\/([^/]+)\/messages$/.exec(requestUrl.pathname);
    if (informationMessages && request.method === "GET") {
      const session = informationSessions.get(decodeURIComponent(informationMessages[1]));
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify({ data: session?.messages ?? [] }));
      return;
    }
    const informationSession = /^\/api\/sessions\/([^/]+)$/.exec(requestUrl.pathname);
    if (informationSession && request.method === "GET") {
      const session = informationSessions.get(decodeURIComponent(informationSession[1]));
      response.writeHead(session ? 200 : 404, { "content-type": "application/json" });
      response.end(JSON.stringify(session ? { session } : { error: "not_found" }));
      return;
    }
    if (requestUrl.pathname === "/api/sessions" && request.method === "POST") {
      const body = await jsonBody();
      const session = { id: String(body.id), title: String(body.title ?? "Information"), preview: null, updated_at: Date.now(), messages: [] };
      informationSessions.set(session.id, session);
      response.writeHead(201, { "content-type": "application/json" });
      response.end(JSON.stringify({ session }));
      return;
    }
    if (requestUrl.pathname === "/api/sessions" && request.method === "GET") {
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify({ data: [...informationSessions.values()].map(({ messages: _messages, ...session }) => session), has_more: false }));
      return;
    }
    const residentRun = /^\/v1\/runs\/([^/]+)$/.exec(requestUrl.pathname);
    if (residentRun && request.method === "GET") {
      const run = residentRuns.get(decodeURIComponent(residentRun[1]));
      response.writeHead(run ? 200 : 404, { "content-type": "application/json" });
      response.end(JSON.stringify(run ? {
        run_id: run.run_id, session_id: run.session_id, status: run.status,
        metadata: run.metadata, last_event_id: run.last_event_id,
        pending_approval_id: run.pending_approval_id,
        pending_clarification_id: run.pending_clarification_id,
      } : { error: "not_found" }));
      return;
    }
    const residentEvents = /^\/v1\/runs\/([^/]+)\/events$/.exec(requestUrl.pathname);
    if (residentEvents && request.method === "GET") {
      const run = residentRuns.get(decodeURIComponent(residentEvents[1]));
      if (!run) {
        response.writeHead(404, { "content-type": "application/json" });
        response.end(JSON.stringify({ error: "not_found" }));
        return;
      }
      response.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-store", connection: "keep-alive" });
      run.stream = response;
      residentEvent(run, "run.started", { status: "running" });
      if (run.scenario === "approval") {
        residentEvent(run, "reasoning.delta", { delta: "先确认目标 Authority，再请求有后果动作。" });
        residentEvent(run, "tool.started", { tool_call_id: "tool_discover_1", name: "mcp__oc_app__contexture_discover", arguments: { query: "Founder review" } });
        residentEvent(run, "tool.done", { tool_call_id: "tool_discover_1", name: "mcp__oc_app__contexture_discover", output: { role: "founder" } });
        run.status = "awaiting_approval";
        run.pending_approval_id = "approval_resident_1";
        residentEvent(run, "approval.requested", { approval_id: run.pending_approval_id, summary: "允许本次写入 Founder review 收据", choices: ["once", "session", "deny"] });
      } else if (run.scenario === "goal") {
        residentEvent(run, "reasoning.delta", { delta: "先读取 Project 树并解析 team/goal，再把 goal Type Project 草案交给 Founder 裁决。" });
        residentEvent(run, "tool.started", { tool_call_id: "tool_goal_read_1", name: "mcp__oc_app__contexture_invoke_read_only", arguments: { ref: "project/list-projects" } });
        residentEvent(run, "tool.done", { tool_call_id: "tool_goal_read_1", name: "mcp__oc_app__contexture_invoke_read_only", output: { parent_project: "quality" } });
        residentEvent(run, "message.delta", { delta: "goal Type Project 草案\n标题：Founder 批准的 Goal\n上级项目：质量与可靠性\n必需 Role：team/goal\n类型：goal\n标签：state:active\n期限：2099-Q4\n验收：批准回执与 Project Resource 事实都能在 Cockpit 中复核。" });
        run.status = "awaiting_approval";
        run.pending_approval_id = "approval_goal_1";
        residentEvent(run, "approval.requested", { approval_id: run.pending_approval_id, summary: "批准由 team/goal 创建 goal Type Project「Founder 批准的 Goal」及其约束资源；尚未写入 Authority", choices: ["once", "session", "deny"] });
      } else if (run.scenario === "clarification") {
        run.status = "awaiting_clarification";
        run.pending_clarification_id = "clarification_resident_1";
        residentEvent(run, "clarify.requested", { clarification_id: run.pending_clarification_id, question: "这次复核应归入哪个 Project？", choices_offered: ["system-e2e", "暂不归档"] });
      } else {
        run.status = "running";
        residentEvent(run, "progress", { text: "正在执行可控制的长任务" });
      }
      return;
    }
    const residentControl = /^\/v1\/runs\/([^/]+)\/(approval|steer|stop)$/.exec(requestUrl.pathname);
    if (residentControl && request.method === "POST") {
      const run = residentRuns.get(decodeURIComponent(residentControl[1]));
      if (!run) {
        response.writeHead(404, { "content-type": "application/json" });
        response.end(JSON.stringify({ error: "not_found" }));
        return;
      }
      const body = await jsonBody();
      const operation = residentControl[2];
      if (operation === "approval") {
        run.pending_approval_id = null;
        run.status = "running";
        residentEvent(run, "approval.resolved", { choice: body.choice });
        const isGoal = run.scenario === "goal";
        residentEvent(run, "tool.started", { tool_call_id: "tool_invoke_1", name: "mcp__oc_app__contexture_invoke", arguments: { capability: isGoal ? "project/create-project + project/resource/write" : "notebook/capture" } });
        // The panel's provider proxy has a bounded response timeout. A real
        // provider acknowledges an approved action before its asynchronous
        // tool completes, so keep that wire truth here too.
        response.writeHead(200, { "content-type": "application/json" });
        response.end(JSON.stringify({ ok: true, status: run.status }));
        const action = isGoal
          ? runResidentGoal(`http://127.0.0.1:${ports.app}`, run.run_id)
          : captureResidentReceipt(`http://127.0.0.1:${ports.app}`, run.run_id);
        void action.then((result) => {
          const message = isGoal
            ? "goal Type Project 已经由 team/goal 完成 Founder 批准并写入 Authority；现在可以在项目资源页复核。"
            : "已完成本次 Founder review 演练，并保留可追溯收据。";
          residentEvent(run, "tool.done", { tool_call_id: "tool_invoke_1", name: "mcp__oc_app__contexture_invoke", output: { receipt_id: isGoal ? "receipt_system_e2e_goal" : "receipt_system_e2e_assistant", result } });
          residentEvent(run, "message.delta", { delta: message });
          residentEvent(run, "usage.final", { total_tokens: 128 });
          finishResident(run, "completed", message);
        }).catch((error) => {
          residentEvent(run, "run.failed", { error: String(error) });
          finishResident(run, "failed", "");
        });
        return;
      } else if (operation === "steer" && run.pending_clarification_id) {
        run.pending_clarification_id = null;
        run.status = "running";
        residentEvent(run, "clarify.resolved", { response: body.message });
        residentEvent(run, "message.delta", { delta: `已归入 ${String(body.message)}。` });
        finishResident(run, "completed", `已归入 ${String(body.message)}。`);
      } else if (operation === "steer") {
        run.controls.push(String(body.message ?? ""));
      } else if (operation === "stop") {
        finishResident(run, "cancelled", "");
      }
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify({ ok: true, status: run.status }));
      return;
    }
    if (requestUrl.pathname === "/v1/runs" && request.method === "POST") {
      const body = await jsonBody();
      if (body?.metadata?.schema === "oc.resident-assistant-entry/1") {
        // Execution-context entry is a distinct Persona flow. Keep its
        // deterministic fixture namespace separate from the Resident control
        // loop so selecting J13 alongside J05 cannot change J05's semantic
        // run identities merely because Playwright orders files differently.
        const run_id = body.metadata?.action_target_ref
          ? `run_execution_context_${String(nextExecutionContextRun++).padStart(2, "0")}`
          : `run_resident_${String(nextResidentRun++).padStart(2, "0")}`;
        const message = String(body.input ?? "");
        const scenario = /goal/i.test(message) ? "goal" : message.includes("澄清") ? "clarification" : message.includes("控制") ? "control" : "approval";
        const run = {
          run_id, session_id: String(body.session_id), status: "running", metadata: body.metadata,
          scenario, events: [], stream: null, last_event_id: null,
          pending_approval_id: null, pending_clarification_id: null, controls: [],
        };
        residentRuns.set(run_id, run);
        const session = informationSessions.get(run.session_id);
        if (session) {
          session.messages.push({ id: `user_${run_id}`, role: "user", content: message });
          session.preview = message;
          session.updated_at = Date.now();
        }
        response.writeHead(201, { "content-type": "application/json" });
        response.end(JSON.stringify({ run_id, status: "running" }));
        return;
      }
      const informationEventId = String(body?.metadata?.information_event_id ?? "");
      response.writeHead(201, { "content-type": "application/json" });
      response.end(JSON.stringify({
        run_id: "run_51515151515151515151515151515151",
        status: "queued",
        information_event_id: informationEventId || null,
      }));
      if (informationEventId && !informationTurns.has(informationEventId)) {
        informationTurns.add(informationEventId);
        setImmediate(() => runInformationTurn(informationEventId, `http://127.0.0.1:${ports.app}`));
      }
      return;
    }
    if (request.method !== "POST" || request.url !== "/jsonrpc.php") {
      response.writeHead(404, { "content-type": "application/json" });
      response.end(JSON.stringify({ error: "not_found" }));
      return;
    }
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    let call;
    try {
      call = JSON.parse(Buffer.concat(chunks).toString("utf8"));
      const result = resultFor(String(call.method ?? ""), call.params ?? {});
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify({ jsonrpc: "2.0", id: call.id ?? null, result }));
    } catch (error) {
      response.writeHead(200, { "content-type": "application/json" });
      response.end(JSON.stringify({ jsonrpc: "2.0", id: call?.id ?? null, error: { code: -32601, message: String(error.message ?? error) } }));
    }
  });
  return server;
}

async function listen(server, port) {
  await new Promise((done, reject) => {
    server.once("error", reject);
    server.listen(port, "127.0.0.1", done);
  });
}

async function stop(exitCode = 0) {
  if (stopping) return;
  stopping = true;
  writeDiagnostics(exitCode);
  for (const { child } of children.reverse()) {
    terminateProcess(child);
  }
  await new Promise((done) => setTimeout(done, 250));
  for (const { child } of children) {
    terminateProcess(child, "SIGKILL");
  }
  try { provider.close(); } catch { /* already closed */ }
  if (!retainFixture) rmSync(fixtureRoot, { recursive: true, force: true });
  process.exit(exitCode);
}

const provider = kanboardWire();
const fatal = (kind, error) => {
  process.stderr.write(`[system-e2e] ${kind}: ${String(error?.stack ?? error)}\n`);
  void stop(1);
};
process.on("uncaughtException", (error) => fatal("uncaught exception", error));
process.on("unhandledRejection", (error) => fatal("unhandled rejection", error));
process.on("SIGINT", () => void stop(130));
process.on("SIGTERM", () => void stop(0));
process.on("SIGHUP", () => void stop(0));
process.on("exit", () => {
  if (!retainFixture) rmSync(fixtureRoot, { recursive: true, force: true });
});

try {
  const webEnvironment = safeEnvironment({
    OC_API_ORIGIN: `http://127.0.0.1:${ports.panel}`,
    VITE_APP_CHANNEL: "next-system-e2e",
    VITE_BUILD_REVISION: "system-e2e",
    VITE_APP_VERSION: "system-e2e",
    VITE_OMNIGENT_WORKBENCH_URL: "https://workbench.invalid/",
    VITE_OMNIGENT_SSO_ENABLED: "0",
  });
  if (reuseVerifiedBuild) {
    if (!existsSync(join(panel, "dist/panel/src/server.js")) || !existsSync(join(webNext, "dist/index.html"))) {
      throw new Error("OC_SYSTEM_E2E_REUSE_VERIFIED_BUILD requires existing Panel and Web production artifacts");
    }
    process.stdout.write("[system-e2e] reusing production artifacts built from the unchanged product source\n");
  } else {
    checked("npm", ["run", "build"], { cwd: panel, env: safeEnvironment() });
    checked("npm", ["run", "build"], { cwd: webNext, env: webEnvironment });
  }
  const contentEnvironment = await startContentFixture();
  checked(join(repo, ".venv/bin/python"), [join(here, "seed.py"), "--root", fixtureRoot], {
    cwd: repo,
    env: safeEnvironment({
      ...contentEnvironment,
      PYTHONPATH: `${repo}:${contextureSource}`,
    }),
  });

  await listen(provider, ports.provider);

  const prefectApi = `http://127.0.0.1:${ports.prefect}/api`;
  const prefectProcess = start("Prefect", join(repo, ".venv/bin/prefect"), ["server", "start", "--host", "127.0.0.1", "--port", String(ports.prefect)], {
    cwd: repo,
    env: safeEnvironment({
      PREFECT_HOME: join(fixtureRoot, "prefect-server"),
      PREFECT_SERVER_ANALYTICS_ENABLED: "false",
      // The contract stack deliberately runs the Prefect server, scheduler,
      // runner and control requests against one disposable SQLite database.
      // Give SQLite enough time to serialize a scheduler commit instead of
      // leaking a transient `database is locked` 503 into a CAS control step.
      PREFECT_SERVER_DATABASE_TIMEOUT: "30.0",
      PREFECT_API_URL: prefectApi,
    }),
  });
  await waitFor(`${prefectApi}/health`, "Prefect", prefectProcess, prefectStartupTimeoutMs);

  const common = {
    ...contentEnvironment,
    OC_PLATFORM_ROOT: fixtureRoot,
    OC_STORAGE_ROOT: fixtureRoot,
    OC_TENANT_ID: "oc",
    OC_ACCOUNT_SESSION_SECRET: contractSessionSecret,
    OC_ACCOUNT_SESSION_TTL_SECONDS: "7200",
    OC_MESSAGE_RECIPIENT_REF: "principal://e2e-owner",
    PREFECT_API_URL: prefectApi,
  };
  const appBase = `http://127.0.0.1:${ports.app}`;
  const appProcess = start("OC App", join(repo, ".venv/bin/python"), ["-m", "oc_app.hosts.service.main"], {
    cwd: repo,
    env: safeEnvironment({
      ...common,
      PYTHONPATH: `${repo}:${contextureSource}`,
      OC_APP_HOST: "127.0.0.1",
      OC_APP_PORT: String(ports.app),
      OC_APP_AUTH_ISSUER: "https://system-e2e.invalid",
      OC_APP_AUTH_RESOURCE: `${appBase}/mcp`,
      OC_APP_TOKEN_VERIFIER: "oc_app.bootstrap.authentication:EnvironmentTokenVerifier",
      OC_APP_TOKENS_JSON: JSON.stringify({
        [handToken]: {
          // EnvironmentTokenVerifier is only the authentication adapter for
          // this isolated machine credential. Its subject must still be the
          // live Account owner, exactly like AccountCredentialTokenVerifier
          // in production; Authorization derives actor_type=agent from the
          // credential_kind claim and resolves every scope server-side.
          subject: "e2e-owner",
          scopes: ["oc:mcp"],
          claims: {
            credential_kind: "hand",
            projects: ["system-e2e"],
            permissions: ["runtime.workbench", "information.manage"],
            permission_revision: 1,
          },
        },
      }),
      OC_NOTEBOOK_DIR: join(fixtureRoot, "notebook"),
      OC_INFORMATION_HERMES_URL: `http://127.0.0.1:${ports.provider}`,
      OC_INFORMATION_HERMES_KEY: "synthetic-information-wire-key",
      // Different authority spelling is intentional: production forbids the
      // Resident and Information roles from sharing one configured endpoint.
      // The isolated wire fixture still accepts both loopback authorities.
      OC_HERMES_ASSISTANT_URL: `http://localhost:${ports.provider}`,
      OC_HERMES_ASSISTANT_KEY: "synthetic-resident-wire-key",
      OC_HERMES_SCHEDULE_URL: `http://127.0.0.1:${ports.provider}`,
      OC_HERMES_SCHEDULE_KEY: "synthetic-schedule-wire-key",
      OC_HANDS_PROVIDER: "omnigent",
      OC_OMNIGENT_INTERNAL_URL: `http://127.0.0.1:${ports.provider}`,
      OC_OMNIGENT_API_TOKEN: "synthetic-omnigent-wire-token",
      KANBOARD_URL: `http://127.0.0.1:${ports.provider}/jsonrpc.php`,
      KANBOARD_API_TOKEN: "synthetic-wire-credential",
    }),
  });
  await waitFor(`${appBase}/health/live`, "OC App", appProcess, serviceStartupTimeoutMs);

  start("Information Delivery Worker", join(repo, ".venv/bin/python"), ["-m", "oc_app.hosts.workers.information_delivery"], {
    cwd: repo,
    env: safeEnvironment({
      ...common,
      PYTHONPATH: `${repo}:${contextureSource}`,
      LARK_APP_ID: "synthetic-information-app",
      LARK_APP_SECRET: "synthetic-information-secret",
      OC_FEISHU_API_BASE_URL: `http://127.0.0.1:${ports.provider}/open-apis`,
      OC_INFORMATION_DELIVERY_POLL_SECONDS: "0.1",
    }),
  });

  const startAutomationWorker = () => {
    if (automationProcess || stopping) return;
    const automationEnvironment = safeEnvironment({
      ...common,
      PYTHONPATH: `${repo}:${contextureSource}`,
      PREFECT_HOME: join(fixtureRoot, "prefect-client"),
      PREFECT_RESULTS_LOCAL_STORAGE_PATH: join(fixtureRoot, "prefect-results"),
      OC_AUTOMATION_RUNTIME_OWNER: "e2e-owner",
      OC_AUTOMATION_CONCURRENCY: String(automationConcurrency),
      OC_HANDS_PROVIDER: "omnigent",
      OC_OMNIGENT_INTERNAL_URL: `http://127.0.0.1:${ports.provider}`,
      OC_OMNIGENT_API_TOKEN: "synthetic-omnigent-wire-token",
      KANBOARD_URL: `http://127.0.0.1:${ports.provider}/jsonrpc.php`,
      KANBOARD_API_TOKEN: "synthetic-wire-credential",
    });
    automationProcess = start("Automation Worker", join(repo, ".venv/bin/python"), ["-m", "automation.prefect_flows", "serve", "--interval", String(automationInterval)], {
      cwd: repo,
      env: automationEnvironment,
      detached: true,
    });
    const dispatchOnce = (attempt = 1) => {
      if (stopping) return;
      const child = start(`Automation Initial Dispatch ${attempt}`, join(repo, ".venv/bin/python"), ["-m", "automation.prefect_flows", "dispatch"], {
        cwd: repo,
        env: automationEnvironment,
      });
      // A successful one-shot dispatch is expected to exit. Retry only the
      // narrow startup race where Prefect has not registered deployments yet.
      expectedExits.add(child);
      child.once("exit", (code) => {
        if (stopping || code === 0) return;
        if (attempt < 3) setTimeout(() => dispatchOnce(attempt + 1), 5_000);
        else void stop(1);
      });
    };
    setTimeout(() => dispatchOnce(), 20_000);
  };
  // The disposable Prefect server uses SQLite. Starting recurring deployments
  // during runner/policy setup creates a maintenance backlog; starting them in
  // the same instant as the first Task commit can starve its Cockpit read.
  // Use the real Kanboard metadata publication as the admission edge, then let
  // the Task/DAG read settle before launching the real Prefect worker. A single
  // real dispatch scan admits the Task; long recurring intervals keep the
  // disposable Prefect SQLite server from starving unrelated browser reads.
  let automationStartScheduled = false;
  automationAdmissionTrigger = () => {
    if (automationStartScheduled || automationProcess || stopping) return;
    automationStartScheduled = true;
    setTimeout(startAutomationWorker, 20_000);
  };

  const panelProcess = start("Panel", process.execPath, ["dist/panel/src/server.js"], {
    cwd: panel,
    env: safeEnvironment({
      ...common,
      OC_APP_BASE_URL: appBase,
      // Keep the isolated Panel wire aligned with the production Compose
      // contract: an evolution provider may need longer than the source-code
      // fallback while it stages an accepted candidate.
      OC_TUNNEL_TIMEOUT_MS: "120000",
      OC_PANEL_HOST: "127.0.0.1",
      OC_PANEL_PORT: String(ports.panel),
      OC_COOKIE_SECURE: "0",
      OC_ACCESS_TOKENS: "",
    }),
  });
  await waitFor(`http://127.0.0.1:${ports.panel}/api/health`, "Panel", panelProcess, serviceStartupTimeoutMs);

  const webProcess = start("Cockpit Next", join(webNext, "node_modules/.bin/vite"), ["preview", "--host", "127.0.0.1", "--port", String(ports.web), "--strictPort"], {
    cwd: webNext,
    env: webEnvironment,
  });
  await waitFor(`http://127.0.0.1:${ports.web}`, "Cockpit Next", webProcess, serviceStartupTimeoutMs);
  process.stdout.write(`[system-e2e] isolated Cockpit Next stack ready on 127.0.0.1:${ports.web}\n`);
} catch (error) {
  process.stderr.write(`[system-e2e] environment failure: ${String(error.message ?? error)}\n`);
  await stop(1);
}

await new Promise(() => {});
