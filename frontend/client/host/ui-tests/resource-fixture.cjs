"use strict";

const { spawn } = require("node:child_process");
const { once } = require("node:events");
const path = require("node:path");
const net = require("node:net");

function timeout(milliseconds, message) {
  return new Promise((_, reject) => {
    const timer = setTimeout(() => reject(new Error(message)), milliseconds);
    timer.unref();
  });
}

function resourceFixtureCommand(environment = process.env, platform = process.platform) {
  const command = environment.OC_STREAM_FIXTURE_EXEC ? JSON.parse(environment.OC_STREAM_FIXTURE_EXEC)
    : environment.OC_DESKTOP_PYTHON ? [environment.OC_DESKTOP_PYTHON]
      : platform === "win32" ? ["py", "-3.12"] : ["python3"];
  if (!Array.isArray(command) || !command.length || command.some((part) => typeof part !== "string")) {
    throw new Error("OC_STREAM_FIXTURE_EXEC must be an executable/argument array");
  }
  return command;
}

async function startResourceFixture() {
  const command = resourceFixtureCommand();
  const listener = net.createServer();
  listener.listen(0, "127.0.0.1");
  await once(listener, "listening");
  const port = listener.address().port;
  await new Promise((resolve, reject) => listener.close((error) => error ? reject(error) : resolve()));
  const child = spawn(command[0], [...command.slice(1), "-m", "oc_app.tests.resource_stream_fixture", "--port", String(port)], {
    cwd: path.resolve(__dirname, "..", "..", "..", ".."), stdio: ["pipe", "pipe", "pipe"], windowsHide: true,
  });
  let stderr = "", output = "", counter = 0;
  child.stderr.setEncoding("utf8").on("data", (chunk) => { stderr = (stderr + chunk).slice(-4000); });
  const ready = new Promise((resolve, reject) => {
    child.stdout.setEncoding("utf8").on("data", (chunk) => {
      output += chunk;
      const line = output.split(/\r?\n/).find((line) => line.startsWith("OC_STREAM_FIXTURE "));
      if (!line) return;
      const metadata = JSON.parse(line.slice("OC_STREAM_FIXTURE ".length));
      if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(metadata.origin)) reject(new Error("Fixture must be loopback only"));
      else resolve(metadata);
    });
    child.once("error", reject);
    child.once("exit", (code) => reject(new Error(`Local fixture exited: ${code}; ${stderr}`)));
  });
  const close = async () => {
    if (!child.pid || child.exitCode !== null) return;
    const exited = once(child, "exit");
    child.stdin.end("stop\n");
    await Promise.race([exited, timeout(10_000, "Local fixture did not shut down")]);
  };
  try {
    const metadata = await Promise.race([ready, timeout(30_000, "Local fixture startup timed out")]);
    const deadline = Date.now() + 15_000;
    for (;;) {
      try {
        const probe = await fetch(`${metadata.origin}/v1/me`, { signal: AbortSignal.timeout(1000) });
        if (!probe.ok) throw new Error("Fixture health probe rejected");
        await probe.arrayBuffer();
        break;
      } catch (error) {
        if (Date.now() >= deadline || error?.cause?.code !== "ECONNREFUSED") throw error;
        await new Promise((resolve) => setTimeout(resolve, 200));
      }
    }
    async function rpc(method, params, notification = false) {
      const response = await fetch(`${metadata.origin}/mcp`, {
        method: "POST",
        headers: { "content-type": "application/json", accept: "application/json, text/event-stream",
          authorization: `Bearer ${metadata.hand}`, "Contexture-Select": "fixture",
          ...(method === "initialize" ? {} : { "MCP-Protocol-Version": "2025-03-26" }) },
        body: JSON.stringify({ jsonrpc: "2.0", method, params, ...(notification ? {} : { id: ++counter }) }),
      });
      if (notification) { await response.arrayBuffer(); return; }
      if (!response.ok) throw new Error(`Fixture MCP HTTP ${response.status}`);
      const value = await response.json();
      if (value.error || value.result?.isError) throw new Error("Fixture MCP request rejected");
      return value.result;
    }
    await rpc("initialize", { protocolVersion: "2025-03-26", capabilities: {},
      clientInfo: { name: "local-stream-acceptance", version: "1" } });
    await rpc("notifications/initialized", {}, true);
    for (const ref of ["fixture", "fixture/publish-message", "fixture/external-file"]) await rpc("tools/call", { name: "contexture_open", arguments: { ref } });
    return {
      ...metadata, close,
      publish: (key, attention = false) => rpc("tools/call", { name: "contexture_invoke", arguments: { ref: "fixture/publish-message", arguments: { key, attention } } }),
      editFile: (body, card = false) => rpc("tools/call", { name: "contexture_invoke", arguments: { ref: "fixture/external-file", arguments: { body, card } } }),
      async reset() {
        const response = await fetch(`${metadata.origin}/_fixture/reset`, {
          method: "POST", headers: { authorization: `Bearer ${metadata.hand}` },
        });
        if (!response.ok) throw new Error(`Fixture reset HTTP ${response.status}`);
        await response.arrayBuffer();
      },
      async reads() {
        const response = await fetch(`${metadata.origin}/_fixture/stats`, { headers: { authorization: `Bearer ${metadata.hand}` } });
        if (!response.ok) throw new Error(`Fixture stats HTTP ${response.status}`);
        return response.json();
      },
    };
  } catch (error) {
    await close();
    throw error;
  }
}

module.exports = { resourceFixtureCommand, startResourceFixture };
