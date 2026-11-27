"use strict";

const { spawn } = require("node:child_process");
const path = require("node:path");

// Python variables a person's machine may carry that must never reconfigure
// the bundled interpreter (a stray PYTHONHOME would load another stdlib).
const HOST_PYTHON_VARIABLES = [
  "PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP", "PYTHONUSERBASE", "PYTHONSAFEPATH",
  "PYTHONEXECUTABLE", "PYTHONINSPECT", "VIRTUAL_ENV", "CONDA_PREFIX",
];

function bundledInterpreter(runtime, platform = process.platform) {
  return platform === "win32"
    ? path.join(runtime, "python", "python.exe")
    : path.join(runtime, "python", "bin", "python3");
}

// The packaged application ships resources/runtime (deployment/native/build_bundle.py):
// one relocatable CPython plus the facade, product sources and dependency
// environments. The facade is an ordinary module of that interpreter.
function runtimeCommand({ packaged, resourcesPath, python = "python3", environment = process.env,
  platform = process.platform }) {
  if (!packaged) {
    return { file: python, args: ["-m", "desktop.runtime"], cwd: path.resolve(__dirname, "..", "..", "..", ".."), env: { ...environment } };
  }
  const runtime = path.join(resourcesPath, "runtime");
  const env = { ...environment };
  for (const name of HOST_PYTHON_VARIABLES) delete env[name];
  const core = path.join(runtime, "envs", "core");
  const search = [path.join(runtime, "facade"), path.join(runtime, "product"), core];
  // A relocatable Windows install does not execute pywin32's site-packages
  // .pth file. Include the same three paths that file would add; otherwise
  // starting the MCP server fails at its first `import pywintypes` even
  // though all of pywin32 is present in the protected runtime.
  if (platform === "win32") search.push(path.join(core, "win32"), path.join(core, "win32", "lib"), path.join(core, "pythonwin"));
  Object.assign(env, {
    PYTHONPATH: search.join(path.delimiter),
    PYTHONNOUSERSITE: "1",
    // Do not let the application launch directory shadow signed modules in
    // the packaged runtime when Python resolves ``-m desktop.runtime``.
    PYTHONSAFEPATH: "1",
    PYTHONDONTWRITEBYTECODE: "1",
    PYTHONUTF8: "1",
    OC_NATIVE_RUNTIME: runtime,
  });
  return { file: bundledInterpreter(runtime, platform), args: ["-s", "-m", "desktop.runtime"], cwd: runtime, env };
}

function invokeRuntime(command, request, { timeout = 900000, spawnProcess = spawn } = {}) {
  return new Promise((resolve, reject) => {
    const child = spawnProcess(command.file, command.args, {
      cwd: command.cwd,
      env: command.env,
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

module.exports = { HOST_PYTHON_VARIABLES, bundledInterpreter, invokeRuntime, runtimeCommand };
