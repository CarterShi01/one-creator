import { createServer } from "node:http";
import { mkdtempSync, mkdirSync, readdirSync, rmSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawn, spawnSync } from "node:child_process";

const here = dirname(fileURLToPath(import.meta.url));
const repo = resolve(here, "../..");
const panel = join(repo, "cockpit/panel");
const webNext = join(repo, "cockpit/web-next");
for (const name of readdirSync(tmpdir())) {
  if (/^oc-system-e2e-[A-Za-z0-9]+$/.test(name)) {
    const candidate = join(tmpdir(), name);
    if (Date.now() - statSync(candidate).mtimeMs > 60 * 60 * 1000) {
      rmSync(candidate, { recursive: true, force: true });
    }
  }
}
const fixtureRoot = mkdtempSync(join(tmpdir(), "oc-system-e2e-"));
const fixtureHome = join(fixtureRoot, "home");
mkdirSync(fixtureHome, { recursive: true });

const ports = {
  provider: Number.parseInt(process.env.OC_SYSTEM_E2E_PROVIDER_PORT ?? "5391", 10),
  app: Number.parseInt(process.env.OC_SYSTEM_E2E_APP_PORT ?? "5392", 10),
  panel: Number.parseInt(process.env.OC_SYSTEM_E2E_PANEL_PORT ?? "5393", 10),
  web: Number.parseInt(process.env.OC_SYSTEM_E2E_WEB_PORT ?? "5394", 10),
};
const children = [];
let stopping = false;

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

function start(name, command, args, { cwd, env }) {
  const child = spawn(command, args, {
    cwd,
    env,
    detached: false,
    stdio: ["ignore", "pipe", "pipe"],
  });
  const tail = [];
  const remember = (chunk) => {
    for (const line of String(chunk).split(/\r?\n/).filter(Boolean)) {
      tail.push(line.replace(/(authorization|cookie|token|password)[=: ]+\S+/gi, "$1=[redacted]"));
      if (tail.length > 80) tail.shift();
    }
  };
  child.stdout.on("data", remember);
  child.stderr.on("data", remember);
  child.once("exit", (code, signal) => {
    if (!stopping) {
      process.stderr.write(`[system-e2e] ${name} exited (${code ?? signal})\n${tail.join("\n")}\n`);
      void stop(1);
    }
  });
  children.push({ name, child });
  return child;
}

async function waitFor(url, name, child, timeoutMs = 45_000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (child?.exitCode != null) throw new Error(`${name} exited before health check`);
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout(1000) });
      if (response.ok) return;
    } catch {
      // Startup is expected to refuse connections until the dependency is ready.
    }
    await new Promise((done) => setTimeout(done, 100));
  }
  throw new Error(`${name} did not become ready at ${url}`);
}

function kanboardWire() {
  let nextProject = 1;
  let nextColumn = 1;
  let nextTask = 1;
  let nextLink = 1;
  let revision = 1;
  const projects = [];
  const columns = [];
  const tasks = [];
  const metadata = new Map();
  const links = [];
  const methods = [];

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
      metadata.set(String(params.task_id), { ...(metadata.get(String(params.task_id)) ?? {}), ...(params.values ?? {}) });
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
  for (const { child } of children.reverse()) {
    if (child.exitCode != null) continue;
    try {
      child.kill("SIGTERM");
    } catch {
      // The child may have exited between the check and signal.
    }
  }
  await new Promise((done) => setTimeout(done, 250));
  for (const { child } of children) {
    if (child.exitCode != null) continue;
    try {
      child.kill("SIGKILL");
    } catch {
      // Already gone.
    }
  }
  try { provider.close(); } catch { /* already closed */ }
  rmSync(fixtureRoot, { recursive: true, force: true });
  process.exit(exitCode);
}

const provider = kanboardWire();
process.on("SIGINT", () => void stop(130));
process.on("SIGTERM", () => void stop(0));
process.on("SIGHUP", () => void stop(0));
process.on("exit", () => rmSync(fixtureRoot, { recursive: true, force: true }));

try {
  checked("npm", ["run", "build"], { cwd: panel, env: safeEnvironment() });
  checked(join(repo, ".venv/bin/python"), [join(here, "seed.py"), "--root", fixtureRoot], {
    cwd: repo,
    env: safeEnvironment({ PYTHONPATH: `${repo}:${join(repo, "vendor/contexture")}` }),
  });

  await listen(provider, ports.provider);

  const common = {
    OC_PLATFORM_ROOT: fixtureRoot,
    OC_STORAGE_ROOT: fixtureRoot,
    OC_ACCOUNT_SESSION_SECRET: "synthetic-system-e2e-session-material-32-bytes",
    OC_ACCOUNT_SESSION_TTL_SECONDS: "3600",
  };
  const appBase = `http://127.0.0.1:${ports.app}`;
  const appProcess = start("OC App", join(repo, ".venv/bin/python"), ["-m", "oc_app.hosts.service.main"], {
    cwd: repo,
    env: safeEnvironment({
      ...common,
      PYTHONPATH: `${repo}:${join(repo, "vendor/contexture")}`,
      OC_APP_HOST: "127.0.0.1",
      OC_APP_PORT: String(ports.app),
      OC_APP_AUTH_ISSUER: "https://system-e2e.invalid",
      OC_APP_AUTH_RESOURCE: `${appBase}/mcp`,
      KANBOARD_URL: `http://127.0.0.1:${ports.provider}/jsonrpc.php`,
      KANBOARD_API_TOKEN: "synthetic-wire-credential",
    }),
  });
  await waitFor(`${appBase}/health/live`, "OC App", appProcess);

  const panelProcess = start("Panel", process.execPath, ["dist/panel/src/server.js"], {
    cwd: panel,
    env: safeEnvironment({
      ...common,
      OC_APP_BASE_URL: appBase,
      OC_PANEL_HOST: "127.0.0.1",
      OC_PANEL_PORT: String(ports.panel),
      OC_COOKIE_SECURE: "0",
      OC_LOGIN_USER: "",
      OC_LOGIN_PASSWORD: "",
      OC_PARTNER_USERS: "[]",
      OC_ACCESS_TOKENS: "",
    }),
  });
  await waitFor(`http://127.0.0.1:${ports.panel}/api/health`, "Panel", panelProcess);

  const webProcess = start("Cockpit Next", join(webNext, "node_modules/.bin/vite"), ["--host", "127.0.0.1", "--port", String(ports.web), "--strictPort"], {
    cwd: webNext,
    env: safeEnvironment({
      OC_API_ORIGIN: `http://127.0.0.1:${ports.panel}`,
      VITE_APP_CHANNEL: "next-system-e2e",
      VITE_BUILD_REVISION: "system-e2e",
      VITE_APP_VERSION: "system-e2e",
      VITE_LEGACY_ORIGIN: "https://legacy.invalid",
      VITE_OMNIGENT_WORKBENCH_URL: "https://workbench.invalid/",
      VITE_OMNIGENT_SSO_ENABLED: "0",
    }),
  });
  await waitFor(`http://127.0.0.1:${ports.web}`, "Cockpit Next", webProcess);
  process.stdout.write(`[system-e2e] isolated Cockpit Next stack ready on 127.0.0.1:${ports.web}\n`);
} catch (error) {
  process.stderr.write(`[system-e2e] environment failure: ${String(error.message ?? error)}\n`);
  await stop(1);
}

await new Promise(() => {});
