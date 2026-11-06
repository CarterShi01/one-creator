import assert from "node:assert/strict";
import { createServer } from "node:http";
import { once } from "node:events";
import test from "node:test";

import { relayNotifications } from "../dist/panel/src/notifications.js";

async function bytes(req) {
  const chunks = [];
  for await (const chunk of req) chunks.push(Buffer.from(chunk));
  return Buffer.concat(chunks);
}

async function listen(server) {
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  return `http://127.0.0.1:${server.address().port}`;
}

test("mobile relay preserves identity and notification methods", async (context) => {
  const seen = [];
  const upstream = createServer(async (req, res) => {
    const body = await bytes(req);
    seen.push({ method: req.method, url: req.url, auth: req.headers.authorization, type: req.headers["content-type"], body });
    res.writeHead(req.url === "/v1/notifications/subscriptions" && req.method === "POST" ? 201 : 200, { "content-type": "application/json" });
    res.end(JSON.stringify({ ok: true, subscription: { subscription_id: "nsub_" + "a".repeat(32) } }));
  });
  const upstreamUrl = await listen(upstream);
  context.after(() => upstream.close());
  const principal = { credential: "account-session", id: "owner" };
  const options = { appUrl: upstreamUrl, bearer: "", timeoutMs: 1000 };
  const proxy = createServer((req, res) => {
    const url = new URL(req.url ?? "/", "http://proxy.local");
    const operation = relayNotifications(req, res, url, principal, options);
    operation.catch((error) => { res.writeHead(500); res.end(String(error)); });
  });
  const proxyUrl = await listen(proxy);
  context.after(() => proxy.close());

  const created = await fetch(`${proxyUrl}/api/notifications/subscriptions`, { method: "POST", headers: { "content-type": "application/json" }, body: '{"endpoint":"https://push.example"}' });
  assert.equal(created.status, 201);
  const patched = await fetch(`${proxyUrl}/api/notifications/subscriptions/nsub_${"a".repeat(32)}`, { method: "PATCH", headers: { "content-type": "application/json" }, body: '{"minimum_severity":"critical"}' });
  assert.equal(patched.status, 200);
  assert.equal(seen.at(-1).method, "PATCH");
  assert.equal(seen.at(-1).url, `/v1/notifications/subscriptions/nsub_${"a".repeat(32)}`);
});
