"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { appLink } = require("../lib/app-link.cjs");

test("public application links only focus OC, its account or connection screen", () => {
  assert.deepEqual(appLink("contextoctopus://open"), { action: "open" });
  assert.deepEqual(appLink("contextoctopus://account/"), { action: "account" });
  assert.deepEqual(appLink("contextoctopus://connection"), { action: "connection" });
  for (const value of [
    "https://open", "contextoctopus://join", "contextoctopus://open?endpoint=https://other",
    "contextoctopus://account#token", "contextoctopus://user@open", "contextoctopus://open:42",
    "contextoctopus://account/signout", "contextoctopus://open\\", "contextoctopus://open\n",
    "contextoctopus://connection?endpoint=https://other", "contextoctopus://connection/#execute",
  ]) assert.throws(() => appLink(value), value);
});

test("connect links only pre-fill a verified OC origin", () => {
  assert.deepEqual(appLink("contextoctopus://connect?origin=https%3A%2F%2Foc.example.com"),
    { action: "connect", origin: "https://oc.example.com" });
  assert.deepEqual(appLink("contextoctopus://connect?origin=http%3A%2F%2F127.0.0.1%3A8787"),
    { action: "connect", origin: "http://127.0.0.1:8787" });
  for (const value of [
    "contextoctopus://connect", "contextoctopus://connect?origin=http%3A%2F%2Foc.example.com",
    "contextoctopus://connect?origin=https%3A%2F%2Foc.example.com%2Fcockpit",
    "contextoctopus://connect?origin=https%3A%2F%2Fa%3Ab%40oc.example.com",
    "contextoctopus://connect?origin=https%3A%2F%2Foc.example.com&token=1",
    "contextoctopus://connect/extra?origin=https%3A%2F%2Foc.example.com",
  ]) assert.throws(() => appLink(value), value);
});
