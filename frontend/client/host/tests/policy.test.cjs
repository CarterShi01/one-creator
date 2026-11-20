"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { endpoint, externalUrl, request, trustedSender, productState } = require("../lib/policy.cjs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

test("OC endpoints require HTTPS remotely and never accept embedded credentials", () => {
  for (const value of ["https://oc.example", "https://oc.example:8443/", "http://127.0.0.1:8787", "http://localhost:8787", "http://[::1]:8787"]) {
    assert.ok(endpoint(value));
  }
  for (const value of [
    "http://oc.example", "file:///C:/Windows", "javascript:alert(1)",
    "https://a:b@oc.example", "https://oc.example?token=secret",
    "https://oc.example/#secret", "https://oc.example/cockpit",
    "http://127.0.0.1.evil.example", "https://oc.example\\@evil.example",
    "https://oc.example\n",
  ]) assert.throws(() => endpoint(value), value);
});

test("browser links cannot invoke arbitrary protocols", () => {
  assert.equal(externalUrl("https://login.example/authorize?code=once"), "https://login.example/authorize?code=once");
  for (const value of ["cmd:whoami", "file:///etc/passwd", "https://a:b@host", "http://remote.example"]) {
    assert.throws(() => externalUrl(value));
  }
});

test("closed action set and explicit mutation consent", () => {
  assert.deepEqual(request({ action: "status" }), { action: "status", input: {} });
  assert.throws(() => request({ action: "spawn", input: {} }));
  for (const action of ["create", "connect-view", "disconnect-view", "owner-continue", "prepare-uninstall"]) {
    assert.throws(() => request({ action, input: { endpoint: "https://oc.example" } }));
  }
  assert.throws(() => request({ action: "status", input: { command: "anything" } }));
  assert.throws(() => request({ action: "status", stateRoot: "other-user" }));
  assert.throws(() => request({ action: "status", input: { payload: "x".repeat(40000) } }));
  for (const action of ["join", "disconnect", "connect-agent"]) {
    assert.throws(() => request({ action, input: { confirmed: true } }));
  }
  assert.equal(request({ action: "connect-view", input: { endpoint: "https://oc.example", confirmed: true } }).action, "connect-view");
  assert.throws(() => request({ action: "connect-view", input: { endpoint: "https://oc.example", confirmed: true, code: "ABCD" } }));
  assert.throws(() => request({ action: "prepare-uninstall", input: { confirmed: true, isUpdated: true } }));
  assert.equal(request({ action: "prepare-uninstall", input: { confirmed: true } }).action, "prepare-uninstall");
  for (const action of ["status", "doctor", "start", "stop", "account-service"]) {
    assert.deepEqual(request({ action, input: {} }), { action, input: {} });
    assert.throws(() => request({ action, input: { confirmed: true } }), /不支持的输入字段/);
  }
});

test("only the exact local main frame gets product IPC", () => {
  const contents = { mainFrame: { url: pathToFileURL(path.resolve("trusted", "index.html")).href } };
  assert.equal(trustedSender({ sender: contents, senderFrame: contents.mainFrame }, contents, contents.mainFrame.url), true);
  assert.equal(trustedSender({ sender: contents, senderFrame: { url: contents.mainFrame.url } }, contents, contents.mainFrame.url), false);
  assert.equal(trustedSender({ sender: {}, senderFrame: contents.mainFrame }, contents, contents.mainFrame.url), false);
  assert.equal(trustedSender({ sender: contents, senderFrame: contents.mainFrame }, contents, "https://oc.example"), false);
});

test("unreserved file URL escaping in 8.3 or tilde installation paths does not reject the trusted page", () => {
  const document = pathToFileURL(path.resolve("RUNNER~1", "OC", "ui", "index.html")).href;
  const contents = { mainFrame: { url: document.replaceAll("%7E", "~").replaceAll("%7e", "~") } };
  assert.equal(trustedSender({ sender: contents, senderFrame: contents.mainFrame }, contents, document), true);
  for (const suffix of ["?command=stop", "#native", "/elsewhere"]) {
    contents.mainFrame.url = document + suffix;
    assert.equal(trustedSender({ sender: contents, senderFrame: contents.mainFrame }, contents, document), false);
  }
});

test("local explicit state selection isolates packaged lifecycle checks without changing defaults", () => {
  const home = path.resolve("test-home");
  const selected = path.resolve("isolated-product");
  assert.deepEqual(productState([], home), { root: path.join(home, ".oc", "product"), custom: false });
  assert.deepEqual(productState(["--", "contextoctopus://open", `--oc-state-root=${selected}`], home),
    { root: path.join(home, ".oc", "product"), custom: false });
  assert.deepEqual(productState([`--oc-state-root=${selected}`], home), { root: selected, custom: true });
  assert.throws(() => productState(["--oc-state-root=relative"], home));
  assert.throws(() => productState([`--oc-state-root=${home}`], home));
  assert.throws(() => productState([`--oc-state-root=${home}${path.sep}.`], home));
  assert.throws(() => productState([`--oc-state-root=${path.parse(home).root}`], home));
  assert.throws(() => productState([`--oc-state-root=${selected}`, `--oc-state-root=${selected}`], home));
});

test("a macOS state directory under a system alias is named by its real location, and nothing else is rewritten", () => {
  const { macSystemPath } = require("../lib/policy.cjs");
  assert.equal(macSystemPath("/tmp/oc-check", "darwin"), "/private/tmp/oc-check");
  assert.equal(macSystemPath("/var/folders/ab/T/oc", "darwin"), "/private/var/folders/ab/T/oc");
  assert.equal(macSystemPath("/tmp", "darwin"), "/private/tmp");
  for (const untouched of ["/private/tmp/oc", "/Users/me/.oc/product", "/tmpfiles/oc", "/Volumes/Disk/oc", "/variable/oc"]) {
    assert.equal(macSystemPath(untouched, "darwin"), untouched);
  }
  assert.equal(macSystemPath("/tmp/oc-check", "linux"), "/tmp/oc-check");
  assert.equal(macSystemPath("C:\\tmp\\oc", "win32"), "C:\\tmp\\oc");
});
