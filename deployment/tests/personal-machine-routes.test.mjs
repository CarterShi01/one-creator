import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { BROWSER_SESSION_MACHINE_PATHS, machineSurface, renderMachineRoutes } from "../personal/generate-machine-routes.mjs";

const source = await readFile(new URL("../personal/public-surface.generated.ts", import.meta.url), "utf8");

test("Personal machine routes preserve the canonical gateway projection and existing browser pages", () => {
  const rows = machineSurface(source);
  const rendered = renderMachineRoutes(source);
  for (const row of rows) {
    assert.ok(rendered.includes(`location ${row.match === "exact" ? "=" : "^~"} ${row.path} {`));
  }
  assert.ok(rendered.includes("location = /health/live {"));
  assert.ok(!rendered.includes("location = /setup {"));
  assert.ok(!rendered.includes("location = /mcp {"));
  for (const path of ["/v1/account/self", "/v1/account/identity-session", "/v1/account/device-authorizations/ABCD-EFGH"]) {
    assert.ok(!rendered.includes(`location = ${path} {`));
  }
  // /v1 is the OC App human API: the Edge forwards it as one location with the
  // session cookie, so the machine projection neither shadows nor blocks it.
  assert.ok(rows.length > 0);
  assert.ok(rows.every((row) => !row.path.startsWith("/v1/") && row.path !== "/v1"));
  assert.ok(!/location\s+(?:=|\^~)?\s*\/v1[\s/]/.test(rendered));
  assert.ok(rendered.includes("location = /api/setup {"));
  assert.ok(rendered.includes("location = /bundle { return 404; }"));
});

test("MCP OAuth consent keeps the browser session while other machine routes strip cookies", () => {
  const rendered = renderMachineRoutes(source);
  const block = (path) => rendered.split("\n\n").find((item) => item.startsWith(`location = ${path} {`)) ?? "";
  assert.match(block("/oauth/authorize"), /include \/etc\/nginx\/oc-app-human-proxy\.conf;/);
  assert.doesNotMatch(block("/oauth/authorize"), /oc-app-proxy\.conf/);
  assert.match(block("/oauth/token"), /include \/etc\/nginx\/oc-app-proxy\.conf;/);
});

test("the Edge forwards /v1 to OC App with the browser session and canonical forwarding headers", async () => {
  const template = await readFile(new URL("../personal/nginx.conf.template", import.meta.url), "utf8");
  const human = await readFile(new URL("../personal/oc-app-human-proxy.conf", import.meta.url), "utf8");
  const block = template.slice(template.indexOf("location /v1/ {")).split("\n    }")[0];
  assert.ok(block.includes("include /etc/nginx/oc-app-human-proxy.conf;"));
  assert.ok(!block.includes("oc-app-proxy.conf;"));
  assert.ok(human.includes("proxy_pass $oc_app_backend;"));
  assert.ok(human.includes("set $oc_app_backend http://oc-app:8932;"));
  assert.ok(human.includes("proxy_set_header Cookie $http_cookie;"));
  assert.ok(human.includes("proxy_set_header Host $host;"));
  assert.ok(human.includes("proxy_set_header X-Forwarded-Proto $scheme;"));
  assert.ok(human.includes("proxy_set_header X-Forwarded-For $remote_addr;"));
  assert.ok(human.includes('proxy_set_header X-Forwarded-Host "";'));
  assert.ok(human.includes('proxy_set_header Forwarded "";'));
  assert.ok(!human.includes("$proxy_add_x_forwarded_for"));
  assert.ok(!human.includes('Cookie ""'));
});

test("the Edge serves the web build only and no longer routes to the Node Panel or a desktop UI", async () => {
  const template = await readFile(new URL("../personal/nginx.conf.template", import.meta.url), "utf8");
  const dockerfile = await readFile(new URL("../personal/edge.Dockerfile", import.meta.url), "utf8");
  for (const removed of ["panel:8787", "$panel_backend", "_oc_desktop", "surface = desktop", "@desktop_ui_unavailable"]) {
    assert.ok(!template.includes(removed), removed);
  }
  assert.ok(template.includes("location /api/ { return 404; }"));
  for (const route of ["/account", "/console", "/app"]) {
    assert.ok(template.includes(`location = ${route} { return 303 \${OC_OFFICIAL_HOME_ORIGIN}/account$is_args$args; }`), route);
  }
  for (const removed of ["desktop-build", "desktop-artifact", "frontend/client", "_oc_desktop", "VITE_API_BASE=/api"]) {
    assert.ok(!dockerfile.includes(removed), removed);
  }
  assert.ok(dockerfile.includes("COPY deployment/personal/public-surface.generated.ts /src/public-surface.generated.ts"));
  assert.ok(dockerfile.includes("COPY deployment/personal/oc-app-human-proxy.conf /etc/nginx/oc-app-human-proxy.conf"));
});

test("only canonical anonymous entrances omit the bearer-presence guard", () => {
  const rendered = renderMachineRoutes(source);
  for (const row of machineSurface(source)) {
    const opening = `location ${row.match === "exact" ? "=" : "^~"} ${row.path} {`;
    const block = rendered.slice(rendered.indexOf(opening)).split("\n}")[0];
    assert.equal(block.includes("$http_authorization"), row.auth === "bearer", row.path);
    const proxy = BROWSER_SESSION_MACHINE_PATHS.has(row.path) ? "oc-app-human-proxy.conf" : "oc-app-proxy.conf";
    assert.ok(block.includes(`include /etc/nginx/${proxy};`), row.path);
  }
});

test("malformed route declarations cannot become nginx directives or anonymous routes", () => {
  for (const row of [
    { path: "/v1/account", match: "exact", auth: "anything" },
    { path: "/v1/../account", match: "exact", auth: "anonymous" },
    { path: "/v1/;return", match: "exact", auth: "bearer" },
    { path: "/v1/account", match: "prefix", auth: "bearer" },
  ]) {
    assert.throws(() => renderMachineRoutes(JSON.stringify(row)));
  }
  const duplicate = '{"path":"/oc","match":"exact","auth":"anonymous"}';
  assert.throws(() => renderMachineRoutes(`${duplicate}\n${duplicate}`));
});

test("shared proxy metadata is overwritten without stripping legitimate authorization", async () => {
  const proxy = await readFile(new URL("../personal/oc-app-proxy.conf", import.meta.url), "utf8");
  assert.ok(proxy.includes("proxy_set_header Authorization $http_authorization;"));
  assert.ok(proxy.includes("proxy_set_header Host oc-app:8932;"));
  assert.ok(proxy.includes('proxy_set_header Forwarded "";'));
  assert.ok(proxy.includes('proxy_set_header X-Forwarded-Host "";'));
  assert.ok(proxy.includes('proxy_set_header Cookie "";'));
  assert.ok(proxy.includes("proxy_set_header X-Forwarded-For $remote_addr;"));
  assert.ok(!proxy.includes("$proxy_add_x_forwarded_for"));
  assert.ok(!proxy.includes("proxy_read_timeout"));
});
