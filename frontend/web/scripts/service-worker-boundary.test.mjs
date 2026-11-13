import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { appShellNavigation, networkOnlyPath, staticAsset } from "../src/pwa/policy.js";
import { mobileStaticAssets } from "./mobile-precache.mjs";

test("PWA never puts OC App API, MCP, health or setup contract requests in a static route", () => {
  for (const path of ["/v1/me", "/v1/projects", "/v1/auth/start?return_to=%2Fcockpit", "/mcp", "/mcp/tools", "/health/live", "/api/setup"]) {
    const url = new URL(path, "https://oc.example");
    assert.equal(networkOnlyPath(url.pathname), true);
    assert.equal(appShellNavigation(url), false);
    for (const destination of ["script", "image", "document", ""]) assert.equal(staticAsset({ destination }, url), false);
  }
});

test("the installed static application shell covers phone resources without caching their data responses", async () => {
  for (const path of ["/cockpit", "/cockpit?v=agent", "/m", "/m/work?task=305", "/m/review?kind=team", "/?v=work"]) {
    assert.equal(appShellNavigation(new URL(path, "https://oc.example")), true);
  }
  for (const path of ["/", "/privacy.html", "/setup", "/account"]) assert.equal(appShellNavigation(new URL(path, "https://oc.example")), false);
  assert.equal(staticAsset({ destination: "script" }, new URL("/assets/entry.js", "https://oc.example")), true);
  assert.equal(staticAsset({ destination: "image" }, new URL("/private/account", "https://oc.example")), false);
  const worker = await readFile(new URL("../src/pwa/sw.js", import.meta.url), "utf8");
  assert.match(worker, /precacheAndRoute\(self\.__WB_MANIFEST\)/);
  assert.match(worker, /appShellNavigation\(url\)/);
});

test("phone install precaches the actual static dependency closure, not desktop dynamic surfaces", () => {
  const manifest = {
    "index.html": { file: "assets/common.js", imports: ["shared"], dynamicImports: ["desktop", "src/mobile-next/index.ts"] },
    shared: { file: "assets/shared.js", css: ["assets/shared.css"] },
    "src/mobile-next/index.ts": { isDynamicEntry: true, file: "assets/phone.js", imports: ["shared"] },
    desktop: { isDynamicEntry: true, file: "assets/desktop.js" },
  };
  const files = mobileStaticAssets(manifest);
  assert(files.has("assets/phone.js")); assert(files.has("assets/common.js")); assert(files.has("assets/shared.css"));
  assert.equal(files.has("assets/desktop.js"), false);
  assert.throws(() => mobileStaticAssets({}), /real mobile/);
});
