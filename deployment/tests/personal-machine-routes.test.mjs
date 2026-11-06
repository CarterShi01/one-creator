import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { machineSurface, renderMachineRoutes } from "../personal/generate-machine-routes.mjs";

const source = await readFile(new URL("../../cockpit/gateway/src/public-surface.generated.ts", import.meta.url), "utf8");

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
  assert.ok(rendered.includes("location /v1/ { return 404; }"));
});

test("only canonical anonymous entrances omit the bearer-presence guard", () => {
  const rendered = renderMachineRoutes(source);
  for (const row of machineSurface(source)) {
    const opening = `location ${row.match === "exact" ? "=" : "^~"} ${row.path} {`;
    const block = rendered.slice(rendered.indexOf(opening)).split("\n}")[0];
    assert.equal(block.includes("$http_authorization"), row.auth === "bearer", row.path);
    assert.ok(block.includes("include /etc/nginx/oc-app-proxy.conf;"));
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
