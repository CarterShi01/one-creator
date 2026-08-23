import assert from "node:assert/strict";
import { upstreamFor } from "./routes.mjs";

assert.equal(upstreamFor("/mcp?session=x"), "http://oc-app:8940");
assert.equal(upstreamFor("/admission"), "http://distribution:8950");
assert.equal(upstreamFor("/bundle/cc"), "http://distribution:8950");
assert.equal(upstreamFor("/v1/hands/founder"), "http://distribution:8950");
assert.equal(upstreamFor("/v1/account/authenticate"), "http://oc-account-api:8941");
assert.equal(upstreamFor("/v1/agent-runs/run-1/events"), "http://oc-runner-relay:8970");
assert.equal(upstreamFor("/v1/snapshot"), "http://oc-cockpit-backend:8948");
assert.equal(upstreamFor("/cockpit/snapshot"), null);
assert.equal(upstreamFor("http://evil.invalid/"), null);
console.log("core edge smoke: 9/9");
