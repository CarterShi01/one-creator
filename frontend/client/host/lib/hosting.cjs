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
// The component ships inside every desktop build (resources/hosting); the
// release gate refuses a build without it. Only a system or architecture the
// client does not support reports hosting unavailable.
//
// What the page shows about the running component comes only from what the
// component says: `oc-hosting run` writes one JSON line per state change on its
// standard output ({"event":"state","state":"starting|ready|degraded|stopping",
// "reason":...}). Nothing is inferred from timers.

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
/** Agent ids come from the Agent directory the component carries; it checks them. */
const AGENT_ID = /^[a-z][a-z0-9-]{0,63}$/;
const CONFIRM_LEVELS = new Set(["ask", "project-files", "never"]);
const COMPONENT_STATES = new Set(["starting", "ready", "degraded", "stopping"]);
const DEGRADED_REASONS = new Set(["no-agent-ready", "no-project-folder", "oc-unreachable", "disk-low", "daily-cap-reached"]);
/** A login command is shown and run as typed; only plain words may reach a terminal. */
const LOGIN_WORD = /^[A-Za-z0-9][A-Za-z0-9._/:=-]{0,63}$|^\/[A-Za-z0-9._-]{1,63}$/;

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
  agent_probe_failed: "托管引擎没能检查这台电脑上的 Agent。请重试；多次出现请导出诊断日志。",
  no_login_command: "这个 Agent 没有可以在终端里运行的登录命令。",
  terminal_failed: "没能打开终端，请自己打开一个终端运行登录命令。",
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

/** Quote one word for a POSIX shell. */
function shellWord(word) {
  return /^[A-Za-z0-9._/:=-]+$/.test(word) ? word : `'${word.replaceAll("'", "'\\''")}'`;
}

/**
 * How to open the system terminal running *argv* (a login command from the
 * Agent directory), or null when this system has no terminal OC knows.
 */
function terminalLaunch(argv, { platform = process.platform, which = () => null } = {}) {
  if (!Array.isArray(argv) || !argv.length || argv.length > 8 || argv.some((word) => typeof word !== "string" || !LOGIN_WORD.test(word))) return null;
  if (platform === "win32") {
    // `start` opens a new console window; `/k` keeps it open after the command.
    return { file: "cmd.exe", args: ["/d", "/c", "start", "", "cmd.exe", "/k", ...argv] };
  }
  const line = argv.map(shellWord).join(" ");
  if (platform === "darwin") {
    const script = line.replaceAll("\\", "\\\\").replaceAll('"', '\\"');
    return { file: "osascript", args: ["-e", `tell application "Terminal" to do script "${script}"`, "-e", 'tell application "Terminal" to activate'] };
  }
  for (const terminal of ["x-terminal-emulator", "gnome-terminal", "konsole", "xterm"]) {
    const found = which(terminal);
    if (!found) continue;
    return terminal === "gnome-terminal" ? { file: found, args: ["--", ...argv] } : { file: found, args: ["-e", ...argv] };
  }
  return null;
}

/** The XDG autostart entry that starts OC when the person signs in (Linux). */
function linuxAutostart({ enabled, home = os.homedir(), executable, fsModule = fs, environment = process.env }) {
  const folder = path.join(environment.XDG_CONFIG_HOME || path.join(home, ".config"), "autostart");
  const file = path.join(folder, "oc-hosting.desktop");
  if (!enabled) { fsModule.rmSync(file, { force: true }); return file; }
  const exec = String(environment.APPIMAGE || executable);
  if (!exec || /[\n"`$\\]/.test(exec)) throw failure("invalid_request");
  fsModule.mkdirSync(folder, { recursive: true });
  fsModule.writeFileSync(file, ["[Desktop Entry]", "Type=Application", "Name=OC",
    `Exec="${exec}"`, "X-GNOME-Autostart-enabled=true", "NoDisplay=false", ""].join("\n"));
  return file;
}

function createHosting({
  command, stateRoot, getConnection, requestToken, removeMachine = async () => {},
  spawnProcess = spawn, onChange = () => {}, log = () => {}, label = machineLabel(),
  now = Date.now, schedule = setTimeout, cancel = clearTimeout, environment = process.env,
  nodePath = process.execPath, openTerminal = async () => { throw failure("terminal_failed"); },
  setAutostart = async () => {},
}) {
  const home = path.join(stateRoot, "hosting");
  const intentFile = path.join(home, "application.json");
  let child = null;
  let phase = "off";
  let snapshot = null;
  let agents = null;
  let error = null;
  /** The last state line the running component wrote, or null when none is running. */
  let reported = null;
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
    // The bundled adapters run on this application's own Node runtime (ELECTRON_RUN_AS_NODE).
    const env = { ...environment, ...command.env, OC_HOSTING_HOME: home, OC_HOSTING_NODE: nodePath, PYTHONUTF8: "1" };
    if (!env.OC_HOSTING_ROOT && command.cwd) env.OC_HOSTING_ROOT = command.cwd;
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
      confirm: CONFIRM_LEVELS.has(snapshot?.confirm) ? snapshot.confirm : "project-files",
      autostart: snapshot?.autostart === true,
      concurrency: snapshot?.concurrency ?? 1,
      holds: snapshot?.holds ?? [],
      tasksToday: snapshot?.budgets?.tasks_started ?? 0,
      taskLimit: snapshot?.budgets?.max_tasks_per_day ?? null,
      agents: Array.isArray(agents?.agents) ? agents.agents.map(agentView) : null,
      engineReady: agents ? agents.engine_ready === true : null,
      // Only what the running component reported; null when it is not running.
      status: child && reported ? reported.state : null,
      degradedReason: child && reported?.state === "degraded" ? reported.reason : null,
      error: error ?? (agents?.engine_ready === false ? "agent_probe_failed" : null),
    };
  }
  function agentView(row) {
    return {
      id: String(row.id), label: String(row.name ?? row.id), state: String(row.state ?? "unknown"),
      allowed: row.allowed !== false, checkedAt: typeof row.checked_at === "string" ? row.checked_at : null,
      installHint: typeof row.install_hint === "string" ? row.install_hint : "",
      loginHint: typeof row.login_hint === "string" ? row.login_hint : "",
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
    reported = null;
    let processHandle;
    try {
      processHandle = spawnProcess(command.file, [...command.args, "run", "--owned"], {
        cwd: command.cwd, env: environmentFor(), stdio: ["pipe", "pipe", "ignore"], windowsHide: true, shell: false,
      });
    } catch {
      phase = "error"; error = "start_failed"; record("start", "failed", "start_failed"); changed();
      return;
    }
    child = processHandle;
    record("start", "ok");
    processHandle.stdin.on("error", () => {});
    processHandle.on("error", () => { /* reported by exit */ });
    let pending = "";
    processHandle.stdout?.setEncoding?.("utf8");
    processHandle.stdout?.on("data", (chunk) => {
      pending += chunk;
      if (pending.length > 64 * 1024) pending = pending.slice(-4096);
      let at;
      while ((at = pending.indexOf("\n")) >= 0) {
        const line = pending.slice(0, at).trim();
        pending = pending.slice(at + 1);
        if (child === processHandle) stateLine(line);
      }
    });
    processHandle.on("exit", () => {
      if (child !== processHandle) return;
      reported = null;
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

  /** One line from the running component; anything that is not a state line is ignored. */
  function stateLine(line) {
    let value;
    try { value = JSON.parse(line); } catch { return; }
    if (!value || value.event !== "state" || !COMPONENT_STATES.has(value.state)) return;
    const reason = value.state === "degraded" && DEGRADED_REASONS.has(value.reason) ? value.reason : null;
    reported = { state: value.state, reason };
    if (value.state === "ready" || value.state === "degraded") phase = "on";
    else if (value.state === "stopping") phase = "stopping";
    record("state", value.state, reason);
    changed();
    if (value.state !== "stopping") void refresh();
  }

  /** Which Agents are ready here; asked automatically when hosting is turned on. */
  async function probeAgents() {
    try {
      agents = await control({ action: "agents" }, AGENTS_TIMEOUT_MS);
      snapshot = agents;
    } catch (problem) { error = problem.code ?? "component_failed"; }
    changed();
    return view();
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
        // The person sees which Agents are ready without pressing anything.
        void probeAgents();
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
        const allowed = ["confirm", "concurrency", "allowedAgents", "autostart"];
        if (!settings || typeof settings !== "object" || Array.isArray(settings) || !Object.keys(settings).length
            || Object.keys(settings).some((key) => !allowed.includes(key))) throw failure("invalid_request");
        const request = {};
        if ("confirm" in settings) {
          if (!CONFIRM_LEVELS.has(settings.confirm)) throw failure("invalid_request");
          request.confirm = settings.confirm;
        }
        if ("autostart" in settings) {
          if (typeof settings.autostart !== "boolean") throw failure("invalid_request");
          request.autostart = settings.autostart;
        }
        if ("concurrency" in settings) {
          if (!Number.isInteger(settings.concurrency) || settings.concurrency < 1 || settings.concurrency > 8) throw failure("invalid_request");
          request.concurrency = settings.concurrency;
        }
        if ("allowedAgents" in settings) {
          if (!Array.isArray(settings.allowedAgents) || settings.allowedAgents.length > 64
              || settings.allowedAgents.some((agent) => typeof agent !== "string" || !AGENT_ID.test(agent))) throw failure("invalid_request");
          request.allowed_agents = settings.allowedAgents;
        }
        const priorAutostart = snapshot?.autostart === true;
        let systemAutostartChanged = false;
        if ("autostart" in request) {
          // The system login item and the component preference are one product
          // setting. Apply the recoverable system side first; if persistence
          // fails, restore it instead of claiming a state that Windows will
          // not honour after restart.
          try {
            await setAutostart(request.autostart);
            systemAutostartChanged = request.autostart !== priorAutostart;
          } catch (cause) { throw failure("component_failed", cause); }
        }
        try {
          snapshot = await control({ action: "configure", settings: request });
        } catch (cause) {
          if (systemAutostartChanged) {
            try { await setAutostart(priorAutostart); } catch { /* retain the original closed failure */ }
          }
          throw cause;
        }
        // Limits are read when hosting starts; apply them now if it is running.
        if (child && Object.keys(request).some((key) => key !== "autostart")) { await halt(); launch(); }
        changed();
        return view();
      });
    },

    /** Ask the engine which Agents on this computer are ready; this may start the engine. */
    detectAgents() {
      return exclusive(async () => {
        agents = await control({ action: "agents" }, AGENTS_TIMEOUT_MS);
        snapshot = agents;
        record("agents", agents.engine_ready === true ? "ok" : "failed",
          agents.engine_ready === true ? null : "agent_probe_failed");
        changed();
        return view();
      });
    },

    /** Open the system terminal with this Agent's login command from the directory. */
    openLogin(agentId) {
      return exclusive(async () => {
        if (typeof agentId !== "string" || !AGENT_ID.test(agentId)) throw failure("invalid_request");
        const row = (agents?.agents ?? []).find((item) => item.id === agentId);
        const argv = Array.isArray(row?.login_command) ? row.login_command : [];
        if (!argv.length) throw failure("no_login_command");
        try { await openTerminal(argv); }
        catch (cause) { throw cause?.code && Object.hasOwn(FAILURES, cause.code) ? cause : failure("terminal_failed", cause); }
        record("login", "opened");
        return view();
      });
    },

    /** At application start: hosting the person left on comes back by itself. */
    async resume() {
      if (!command) return view();
      await refresh();
      // Repair a login item removed by an updater or external cleanup when OC
      // is next opened manually. The component preference remains authority.
      try { await setAutostart(snapshot?.autostart === true); }
      catch { error = "component_failed"; record("autostart", "failed", "component_failed"); changed(); }
      const connection = getConnection();
      const wanted = intent();
      if (wanted.wanted && connection?.origin && connection.signedIn && wanted.origin === connection.origin
          && snapshot?.enabled && snapshot.oc_url === connection.origin) {
        launch();
        if (!agents) void probeAgents();
      }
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

module.exports = {
  FAILURES, MANIFEST_SCHEMA, RESTART_DELAYS_MS, createHosting, hostingCommand, linuxAutostart, machineLabel, terminalLaunch,
};
