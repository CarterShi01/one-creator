"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { appLink } = require("../lib/app-link.cjs");

test("public application links only focus OC or its account surface", () => {
  assert.equal(appLink("contextoctopus://open"), "open");
  assert.equal(appLink("contextoctopus://account/"), "account");
  for (const value of [
    "https://open", "contextoctopus://join", "contextoctopus://open?endpoint=https://other",
    "contextoctopus://account#token", "contextoctopus://user@open", "contextoctopus://open:42",
    "contextoctopus://account/signout", "contextoctopus://open\\", "contextoctopus://open\n",
  ]) assert.throws(() => appLink(value), value);
});
