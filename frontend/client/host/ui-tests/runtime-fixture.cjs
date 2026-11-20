"use strict";

// Explicit test transport. It is never packaged or selected by a packaged app.
const fs = require("node:fs");
const path = require("node:path");
let input = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (chunk) => { input += chunk; });
process.stdin.on("end", async () => {
  const request = JSON.parse(input);
  if (request.action === "status" && process.env.OC_DESKTOP_FIXTURE_DELAY_STATUS === "1") {
    await new Promise((resolve) => setTimeout(resolve, 3000));
  }
  if (request.action === "account-service") {
    const origin = process.env.OC_DESKTOP_FIXTURE_OFFICIAL_ORIGIN;
    process.stdout.write(JSON.stringify({ ok: true, result: origin
      ? { available: true, officialOrigin: origin }
      : { available: false, reason: "此开发预览未配置官方账户入口。私有 OC 仍可使用。" },
    }));
    return;
  }
  if (request.action === "status" && process.env.OC_DESKTOP_FIXTURE_STATUS_FAIL === "1") {
    process.stdout.write("invalid backend result");
    process.exitCode = 1;
    return;
  }
  fs.mkdirSync(request.stateRoot, { recursive: true });
  const file = path.join(request.stateRoot, "fixture.json");
  let state = fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, "utf8"))
    : { mode: null, endpoint: null, phase: "unconfigured", history: [] };
  state.history.push(request.action);
  if (request.action === "prepare-uninstall") {
    if (process.env.OC_DESKTOP_FIXTURE_UNINSTALL_FAIL === "1") {
      process.stdout.write(JSON.stringify({ ok: false, error: {
        code: "revocation_unconfirmed", message: "撤销尚未确认，卸载准备未完成。",
      } }));
      process.exitCode = 1;
      return;
    }
    const previousMode = state.mode;
    state = { mode: null, endpoint: null, phase: "unconfigured", history: state.history };
    fs.writeFileSync(file, JSON.stringify(state));
    process.stdout.write(JSON.stringify({ ok: true, result: {
      prepared: true, safeToUninstall: true, dataPreserved: true,
      authority: "revoked", previousMode, state,
    } }));
    return;
  }
  if (request.action === "doctor") {
    const ready = process.env.OC_DESKTOP_FIXTURE_DOCTOR_FAIL !== "1";
    process.stdout.write(JSON.stringify({
      ok: true, result: { ...state, doctor: {
        host_ready: ready,
        checks: ready ? [] : [{ status: "fail", summary: "磁盘剩余空间不足 1 GB，请清理后重试。" }],
      } },
    }));
    return;
  }
  if (request.action === "stop" && process.env.OC_DESKTOP_FIXTURE_STOP_FAIL === "1") {
    process.stdout.write(JSON.stringify({ ok: false, error: { code: "stop_unconfirmed", message: "无法确认本机执行已停止" } }));
    process.exitCode = 1;
    return;
  }
  if (request.action === "create") {
    if (process.env.OC_DESKTOP_FIXTURE_OWNER_REQUIRED === "1") {
      state = {
        ...state, mode: "create", endpoint: process.env.OC_DESKTOP_FIXTURE_ENDPOINT || "http://127.0.0.1:8787",
        phase: "authorization-required", local: { installed: true, ready: true },
        authorization: { verificationUrl: "https://home.example/console#claim=2222-3333" },
      };
      fs.writeFileSync(file, JSON.stringify(state));
      process.stdout.write(JSON.stringify({ ok: true, result: state }));
      return;
    }
    process.stdout.write(JSON.stringify({ ok: false, error: { code: "prerequisite_missing", message: "测试环境无法启动 OC；未建立本地主脑。" } }));
    process.exitCode = 1;
    return;
  }
  if (request.action === "connect-view") {
    state = { ...state, mode: "join", endpoint: request.input.endpoint, phase: "ready", viewerOnly: true };
  }
  // The claim is accepted in the browser between two checks: the first check
  // still reports the pending claim, the next one finishes the Owner.
  if (request.action === "owner-continue") {
    const checks = state.history.filter((action) => action === "owner-continue").length;
    if (checks > 1 || !state.authorization) { state.phase = "ready"; delete state.authorization; }
  }
  if (request.action === "start") state.phase = "ready";
  if (request.action === "stop") state.phase = "stopped";
  if (request.action === "disconnect-view") state = { mode: null, endpoint: null, phase: "unconfigured", history: state.history };
  fs.writeFileSync(file, JSON.stringify(state));
  process.stdout.write(JSON.stringify({ ok: true, result: state }));
});
