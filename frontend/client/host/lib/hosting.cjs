"use strict";

// Hosting Agents on this computer ("本机托管").
//
// A person turns hosting on in the application; the application then owns a
// local process that takes Tasks from the connected OC and drives the Agents
// installed here. Nothing is installed separately, typed in a terminal or
// pasted: the application asks the OC it is signed in to for this computer's
// own hosting credential and hands it to the hosting component, which keeps it
// in its private state. The page never sees that credential or the one-time
// code that buys it.
//
// The component ships inside the application (resources/hosting). When a build
// does not carry it for this system, hosting reports itself unavailable and
// nothing else in the application changes.

const { spawn } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const MANIFEST_SCHEMA = "oc.client-hosting/1";
const CONTROL_TIMEOUT_MS = 60_000;
const AGENTS_TIMEOUT_MS = 180_000;
const STOP_GRACE_MS = 20_000;
/** A hosting process that keeps dying is not restarted forever. */
const RESTART_DELAYS_MS = [2_000, 5_000, 15_000, 60_000];
const RESTART_WINDOW_MS = 10 * 60_000;
const PROJECT = /^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/;
const AGENT_KINDS = new Set(["claude", "codex", "cursor", "opencode", "qwen", "kimi", "kiro", "goose",
  "antigravity", "pi", "copilot"]);

/** Why hosting did not do what was asked; the interface words each one. */
const FAILURES = Object.freeze({
  not_bundled: "这个版本的 OC 在这台电脑的系统上还不能托管 Agent。",
  not_connected: "请先连接一个 OC，并允许这台电脑连接。",
  registration_refused: "OC 没有为这台电脑签发托管凭据，请重试。",
  registration_failed: "这台电脑没能向 OC 登记，请重试。",
  component_failed: "托管组件没有正常回应，请重试；多次出现请导出诊断日志。",
  start_failed: "托管没能启动。",
  keeps_stopping: "托管反复自行停止，已不再自动重启。请查看这台电脑上的 Agent 是否可用，然后重新开启。",
  invalid_project: "这个文件夹不能用于托管。请选一个具体的项目文件夹，不要选整个磁盘或主目录。",
  invalid_request: "托管设置无效。",
  busy: "托管正在处理上一个操作，请稍候。",
});

function failure(code, cause) {
  const error = new Error(FAILURES[code] ?? FAILURES.component_failed, cause ? { cause } : undefined);
  error.code = Object.hasOwn(FAILURES, code) ? code : "component_failed";
  return error;
}

/** A readable name for this computer in the OC's machine list. */
function machineLabel(hostname = os.hostname()) {
  const cleaned = String(hostname || "").replace(/[^\p{L}\p{N} ._-]+/gu, " ").trim().slice(0, 60);
  return cleaned || "这台电脑";
}

/**
 * How to start the bundled hosting component, or null when this build has none.
 *
 * A packaged application reads resources/hosting/hosting.json, written by the
 * release build: `{schema, file, args?, env?}` with `file` relative to that
 * folder and `{root}` in an `env` value standing for the folder itself.
 * Nothing outside the folder can be named as the program to run. A development run may point
 * at a checkout with OC_DESKTOP_HOSTING_COMMAND (`{file, args?, cwd?}`).
 */
function hostingCommand({ packaged, resourcesPath, environment = process.env, exists = fs.existsSync,
  read = (file) => fs.readFileSync(file, "utf8") }) {
  if (!packaged) {
    const raw = environment.OC_DESKTOP_HOSTING_COMMAND;
    if (!raw) return null;
    let value;
    try { value = JSON.parse(raw); } catch { return null; }
    if (!value || typeof value.file !== "string" || !value.file) return null;
    return {
      file: value.file, args: Array.isArray(value.args) ? value.args.map(String) : [],
      cwd: typeof value.cwd === "string" ? value.cwd : undefined, env: {},
    };
  }
  const root = path.join(resourcesPath, "hosting");
  const manifest = path.join(root, "hosting.json");
  if (!exists(manifest)) return null;
  let value;
  try { value = JSON.parse(read(manifest)); } catch { return null; }
  if (!value || value.schema !== MANIFEST_SCHEMA || typeof value.file !== "string" || !value.file
      || path.isAbsolute(value.file) || value.file.split(/[\\/]/).includes("..")) return null;
  const file = path.join(root, value.file);
  if (!exists(file)) return null;
  const env = {};
  for (const [key, item] of Object.entries(value.env && typeof value.env === "object" ? value.env : {})) {
    // `{root}` stands for the component's own folder, wherever the application was installed.
    if (/^[A-Z][A-Z0-9_]{0,63}$/.test(key) && typeof item === "string" && item.length <= 4096) env[key] = item.replaceAll("{root}", root);
  }
  return {
    file, cwd: root, env,
    args: Array.isArray(value.args) ? value.args.filter((item) => typeof item === "string").slice(0, 16) : [],
  };
}

function createHosting({
  command, stateRoot, getConnection, requestToken, removeMachine = async () => {},
  spawnProcess = spawn, onChange = () => {}, log = () => {}, label = machineLabel(),
  now = Date.now, schedule = setTimeout, cancel = clearTimeout, environment = process.env,
}) {
  const home = path.join(stateRoot, "hosting");
  const intentFile = path.join(home, "application.json");
  let child = null;
  let phase = "off";
  let snapshot = null;
  let agents = null;
  let error = null;
  let busy = false;
  let restartTimer = null;
  let restarts = [];
  let stopping = null;

  function record(stage, result, code = null) {
    try { log({ event: "hosting", stage, result, code }); } catch { /* logging must not break hosting */ }
  }

  /** Whether the person left hosting on, and for which OC; a convenience, never an authority. */
  function intent() {
    try {
      const value = JSON.parse(fs.readFileSync(intentFile, "utf8"));
      return { wanted: value.wanted === true, origin: typeof value.origin === "string" ? value.origin : null };
    } catch { return { wanted: false, origin: null }; }
  }
  function remember(wanted, origin) {
    fs.mkdirSync(home, { recursive: true, mode: 0o700 });
    fs.writeFileSync(intentFile, JSON.stringify({ wanted, origin }), { mode: 0o600 });
  }

  function environmentFor() {
    const env = { ...environment, ...command.env, OC_AUTOPILOT_HOME: home, PYTHONUTF8: "1" };
    // A person's own Python settings must not reconfigure the bundled component.
    for (const name of ["PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP", "VIRTUAL_ENV"]) {
      if (!(name in command.env)) delete env[name];
    }
    return env;
  }

  /** One request to the component: JSON in, one JSON document out. */
  function control(request, timeoutMs = CONTROL_TIMEOUT_MS) {
    return new Promise((resolve, reject) => {
      let processHandle;
      try {
        processHandle = spawnProcess(command.file, [...command.args, "hosting"], {
          cwd: command.cwd, env: environmentFor(), stdio: ["pipe", "pipe", "pipe"], windowsHide: true, shell: false,
        });
      } catch (cause) { reject(failure("component_failed", cause)); return; }
      let output = "";
      let settled = false;
      const finish = (problem, value) => {
        if (settled) return;
        settled = true;
        cancel(timer);
        problem ? reject(problem) : resolve(value);
      };
      const timer = schedule(() => { processHandle.kill(); finish(failure("component_failed")); }, timeoutMs);
      processHandle.on("error", (cause) => finish(failure("component_failed", cause)));
      processHandle.stdin.on("error", () => finish(failure("component_failed")));
      processHandle.stdout.setEncoding("utf8");
      processHandle.stdout.on("data", (chunk) => {
        output += chunk;
        if (output.length > 1024 * 1024) { processHandle.kill(); finish(failure("component_failed")); }
      });
      // The component's diagnostics can name local paths; they stay out of the page.
      processHandle.stderr.on("data", () => {});
      processHandle.on("close", () => {
        let answer;
        try { answer = JSON.parse(output); } catch { finish(failure("component_failed")); return; }
        if (!answer || typeof answer !== "object") { finish(failure("component_failed")); return; }
        if (answer.ok !== true) { finish(failure(typeof answer.code === "string" ? answer.code : "component_failed")); return; }
        finish(null, answer);
      });
      processHandle.stdin.end(JSON.stringify(request));
    });
  }

  function view() {
    const available = Boolean(command);
    const connection = available ? getConnection() : null;
    return {
      available,
      reason: available ? null : "not_bundled",
      phase: available ? phase : "unavailable",
      // Hosting serves the OC this application is connected to, and only that one.
      enabled: Boolean(snapshot?.enabled && connection?.origin && snapshot.oc_url === connection.origin),
      running: Boolean(child),
      machineLabel: snapshot?.machine_label ?? label,
      projects: snapshot?.projects ?? {},
      allowedAgents: snapshot?.allowed_agents ?? [],
      fullAccess: snapshot?.full_access === true,
      concurrency: snapshot?.concurrency ?? 1,
      holds: snapshot?.holds ?? [],
      tasksToday: snapshot?.budgets?.tasks_started ?? 0,
      taskLimit: snapshot?.budgets?.max_tasks_per_day ?? null,
      agents: agents?.agents ?? null,
      engineReady: agents ? agents.engine_ready === true : null,
      error,
    };
  }
  function changed() { try { onChange(view()); } catch { /* an observer cannot break hosting */ } }

  async function refresh() {
    if (!command) return view();
    try { snapshot = await control({ action: "status" }); }
    catch (problem) { error = problem.code; }
    changed();
    return view();
  }

  function clearRestart() {
    if (restartTimer !== null) cancel(restartTimer);
    restartTimer = null;
  }

  function launch() {
    if (child || !command) return;
    clearRestart();
    phase = "starting";
    error = null;
    let processHandle;
    try {
      processHandle = spawnProcess(command.file, [...command.args, "run", "--owned"], {
        cwd: command.cwd, env: environmentFor(), stdio: ["pipe", "ignore", "ignore"], windowsHide: true, shell: false,
      });
    } catch {
      phase = "error"; error = "start_failed"; record("start", "failed", "start_failed"); changed();
      return;
    }
    child = processHandle;
    record("start", "ok");
    processHandle.stdin.on("error", () => {});
    processHandle.on("error", () => { /* reported by exit */ });
    // The component has no "ready" message; a process that is still there
    // after its start-up checks is running.
    const settle = schedule(() => { if (child === processHandle) { phase = "on"; changed(); void refresh(); } }, 1_500);
    processHandle.on("exit", () => {
      cancel(settle);
      if (child !== processHandle) return;
      child = null;
      const wanted = intent().wanted && !stopping;
      record("exit", wanted ? "failed" : "ok", wanted ? "start_failed" : null);
      if (!wanted) { phase = "off"; changed(); return; }
      const at = now();
      restarts = [...restarts.filter((time) => at - time < RESTART_WINDOW_MS), at];
      if (restarts.length > RESTART_DELAYS_MS.length) {
        // The person is told, and nothing restarts behind their back.
        phase = "error"; error = "keeps_stopping"; remember(false, intent().origin);
        record("restart", "failed", "keeps_stopping"); changed();
        return;
      }
      phase = "starting";
      changed();
      restartTimer = schedule(() => { restartTimer = null; if (intent().wanted) launch(); },
        RESTART_DELAYS_MS[restarts.length - 1]);
    });
    changed();
  }

  /** Close the owner channel: the component hands its Tasks back and exits. */
  function halt() {
    clearRestart();
    if (!child) { phase = "off"; return Promise.resolve(); }
    if (stopping) return stopping;
    const processHandle = child;
    phase = "stopping";
    changed();
    stopping = new Promise((resolve) => {
      const force = schedule(() => { try { processHandle.kill(); } catch { /* already gone */ } }, STOP_GRACE_MS);
      processHandle.once("exit", () => { cancel(force); resolve(); });
      try { processHandle.stdin.end(); } catch { try { processHandle.kill(); } catch { /* already gone */ } }
    }).then(() => { stopping = null; if (child === processHandle) child = null; phase = "off"; record("stop", "ok"); changed(); });
    return stopping;
  }

  async function exclusive(task) {
    if (!command) throw failure("not_bundled");
    if (busy) throw failure("busy");
    busy = true;
    // What the person does next starts from a clean slate; a new failure is said anew.
    error = null;
    try { return await task(); }
    catch (problem) {
      error = problem.code ?? "component_failed";
      changed();
      throw problem.code ? problem : failure("component_failed", problem);
    } finally { busy = false; }
  }

  return {
    state: view,
    refresh,

    /** Turn hosting on for the connected OC; registers this computer the first time. */
    enable() {
      return exclusive(async () => {
        const connection = getConnection();
        if (!connection?.origin || !connection.signedIn) throw failure("not_connected");
        error = null;
        snapshot = await control({ action: "status" });
        if (!(snapshot.enabled && snapshot.oc_url === connection.origin)) {
          record("register", "begin");
          let token;
          try { token = await requestToken(); } catch (cause) { record("register", "failed", "registration_refused"); throw failure("registration_refused", cause); }
          if (typeof token !== "string" || !/^[A-Za-z0-9._~-]{20,512}$/.test(token)) {
            record("register", "failed", "registration_refused");
            throw failure("registration_refused");
          }
          snapshot = await control({ action: "enable", oc_url: connection.origin, token, label });
          record("register", "ok");
        }
        restarts = [];
        remember(true, connection.origin);
        launch();
        return view();
      });
    },

    /** Stop hosting. This computer stays registered, so turning it on again is immediate. */
    disable() {
      return exclusive(async () => {
        remember(false, intent().origin);
        error = null;
        await halt();
        await refresh();
        return view();
      });
    },

    /** Stop, withdraw this computer's hosting credential at the OC and forget the local one. */
    remove() {
      return exclusive(async () => {
        remember(false, null);
        await halt();
        const machine = snapshot?.machine;
        if (machine && snapshot?.enabled) {
          try { await removeMachine(machine); } catch { /* the local credential is deleted regardless */ }
        }
        snapshot = await control({ action: "disable" });
        agents = null;
        error = null;
        record("remove", "ok");
        changed();
        return view();
      });
    },

    addProject(project, folder) {
      return exclusive(async () => {
        if (typeof project !== "string" || !PROJECT.test(project) || typeof folder !== "string" || !path.isAbsolute(folder)) {
          throw failure("invalid_project");
        }
        snapshot = await control({ action: "project-add", project, folder });
        error = null;
        changed();
        return view();
      });
    },

    removeProject(project) {
      return exclusive(async () => {
        if (typeof project !== "string" || !PROJECT.test(project)) throw failure("invalid_request");
        snapshot = await control({ action: "project-remove", project });
        changed();
        return view();
      });
    },

    configure(settings) {
      return exclusive(async () => {
        const allowed = ["fullAccess", "concurrency", "allowedAgents"];
        if (!settings || typeof settings !== "object" || Array.isArray(settings) || !Object.keys(settings).length
            || Object.keys(settings).some((key) => !allowed.includes(key))) throw failure("invalid_request");
        const request = {};
        if ("fullAccess" in settings) {
          if (typeof settings.fullAccess !== "boolean") throw failure("invalid_request");
          request.full_access = settings.fullAccess;
        }
        if ("concurrency" in settings) {
          if (!Number.isInteger(settings.concurrency) || settings.concurrency < 1 || settings.concurrency > 8) throw failure("invalid_request");
          request.concurrency = settings.concurrency;
        }
        if ("allowedAgents" in settings) {
          if (!Array.isArray(settings.allowedAgents) || settings.allowedAgents.some((agent) => !AGENT_KINDS.has(agent))) throw failure("invalid_request");
          request.allowed_agents = settings.allowedAgents;
        }
        snapshot = await control({ action: "configure", settings: request });
        // Limits are read when hosting starts; apply them now if it is running.
        if (child) { await halt(); launch(); }
        changed();
        return view();
      });
    },

    /** Ask the engine which Agents on this computer are ready; this may start the engine. */
    detectAgents() {
      return exclusive(async () => {
        agents = await control({ action: "agents" }, AGENTS_TIMEOUT_MS);
        snapshot = agents;
        changed();
        return view();
      });
    },

    /** At application start: hosting the person left on comes back by itself. */
    async resume() {
      if (!command) return view();
      await refresh();
      const connection = getConnection();
      const wanted = intent();
      if (wanted.wanted && connection?.origin && connection.signedIn && wanted.origin === connection.origin
          && snapshot?.enabled && snapshot.oc_url === connection.origin) launch();
      return view();
    },

    /** The connection changed or this computer signed out: hosting for the old OC stops. */
    async connectionChanged() {
      if (!command) return;
      const connection = getConnection();
      if (child && !(connection?.origin && connection.signedIn && snapshot?.oc_url === connection.origin)) {
        remember(false, intent().origin);
        await halt();
      }
      changed();
    },

    /** Application exit: hand Tasks back before the process goes away. */
    shutdown() { return halt(); },
  };
}

module.exports = { FAILURES, MANIFEST_SCHEMA, RESTART_DELAYS_MS, createHosting, hostingCommand, machineLabel };
