"use strict";

const { spawn } = require("node:child_process");
const path = require("node:path");

function runtimeCommand({ packaged, resourcesPath, python = "python3" }) {
  return packaged
    ? { file: path.join(resourcesPath, "runtime", "oc-runtime", process.platform === "win32" ? "oc-runtime.exe" : "oc-runtime"), args: [] }
    : { file: python, args: ["-m", "desktop.runtime"], cwd: path.resolve(__dirname, "..", "..", "..", "..") };
}

function invokeRuntime(command, request, { timeout = 900000, spawnProcess = spawn } = {}) {
  return new Promise((resolve, reject) => {
    const child = spawnProcess(command.file, command.args, {
      cwd: command.cwd,
      stdio: ["pipe", "pipe", "pipe"],
      windowsHide: true,
      shell: false,
    });
    let output = "";
    let settled = false;
    const finish = (error, value) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      error ? reject(error) : resolve(value);
    };
    const timer = setTimeout(() => {
      child.kill();
      finish(new Error("操作等待超时。结果尚未确认，请先检查状态，不要重复创建或授权。"));
    }, timeout);
    child.on("error", () => finish(new Error("无法启动 OC 运行组件。请检查安装完整性或修复安装。")));
    child.stdout.setEncoding("utf8");
    child.stdin.on("error", () => finish(new Error("OC 运行组件未能接收请求。")));
    child.stdout.on("data", (chunk) => {
      output += chunk.toString("utf8");
      if (Buffer.byteLength(output) > 2 * 1024 * 1024) {
        child.kill();
        finish(new Error("OC 运行组件输出超出限制，操作结果尚未确认。"));
      }
    });
    // stderr can contain upstream credentials or shell traces. Do not send it to the renderer.
    child.stderr.on("data", () => {});
    child.on("close", (code) => {
      if (settled) return;
      let response;
      try { response = JSON.parse(output); }
      catch { finish(new Error("OC 运行组件未返回有效结果，不能确认操作成功。")); return; }
      if (code !== 0 || response?.ok !== true) {
        const message = response?.error?.message;
        finish(new Error(typeof message === "string" ? message : "OC 操作失败，未确认任何成功状态。"));
        return;
      }
      if (!response.result || typeof response.result !== "object" || Array.isArray(response.result)) {
        finish(new Error("OC 运行组件返回了无效的结果结构。"));
        return;
      }
      finish(null, response.result);
    });
    child.stdin.end(JSON.stringify(request));
  });
}

module.exports = { invokeRuntime, runtimeCommand };
