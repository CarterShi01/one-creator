"use strict";

// A process-level stand-in for the protected hosting component. Electron owns
// it exactly as it owns the real component: one JSON control request per short
// process, and a long `run --owned` process that exits when stdin closes.
const fs = require("node:fs");
const path = require("node:path");

const home = process.env.OC_HOSTING_HOME;
if (!home) process.exit(2);
const stateFile = path.join(home, "ui-fixture.json");
const initial = {
  enabled: false, oc_url: null, projects: {}, confirm: "project-files", autostart: false, concurrency: 1,
  allowed_agents: [], machine: "machine://electron-fixture", machine_label: "Electron fixture",
};

function readState() {
  try { return { ...initial, ...JSON.parse(fs.readFileSync(stateFile, "utf8")) }; }
  catch { return { ...initial }; }
}

function writeState(state) {
  fs.mkdirSync(home, { recursive: true, mode: 0o700 });
  fs.writeFileSync(stateFile, JSON.stringify(state), { mode: 0o600 });
}

if (process.argv.slice(2).join(" ") === "run --owned") {
  // The real component reports its state line by line on stdout.
  process.stdout.write(`${JSON.stringify({ event: "state", state: "starting", reason: null })}\n`);
  process.stdout.write(`${JSON.stringify({ event: "state", state: "ready", reason: null })}\n`);
  process.stdin.resume();
  process.stdin.on("end", () => {
    process.stdout.write(`${JSON.stringify({ event: "state", state: "stopping", reason: null })}\n`);
    process.exit(0);
  });
} else if (process.argv.at(-1) === "hosting") {
  let raw = "";
  process.stdin.setEncoding("utf8");
  process.stdin.on("data", (chunk) => { raw += chunk; });
  process.stdin.on("end", () => {
    const request = JSON.parse(raw);
    const state = readState();
    if (request.action === "enable") {
      if (!/^oc_bootstrap_[A-Za-z0-9._~-]{10,}$/.test(request.token ?? "")) {
        process.stdout.write(JSON.stringify({ ok: false, code: "registration_failed" }));
        return;
      }
      Object.assign(state, { enabled: true, oc_url: request.oc_url, machine_label: request.label });
    } else if (request.action === "disable") {
      Object.assign(state, { enabled: false, oc_url: null });
    } else if (request.action === "project-add") {
      state.projects[request.project] = request.folder;
    } else if (request.action === "project-remove") {
      delete state.projects[request.project];
    } else if (request.action === "configure") {
      Object.assign(state, request.settings);
    }
    writeState(state);
    const agents = request.action === "agents"
      ? { engine_ready: true, agents: [{ id: "claude", name: "Claude Code", state: "ready", allowed: true,
        checked_at: "2026-11-24T08:00:00Z", install_hint: "npm install -g @anthropic-ai/claude-code",
        login_hint: "claude /login", login_command: ["claude", "/login"] }] }
      : {};
    process.stdout.write(JSON.stringify({
      ok: true, schema: "oc.hosting/1", ...state, ...agents, holds: [],
      budgets: { tasks_started: 0, max_tasks_per_day: 8 },
    }));
  });
} else {
  process.exit(2);
}
