import assert from "node:assert/strict";
import test from "node:test";
import {
  advanceJourney, cloudProviders, connectionLinks, createJourney, journeyStorageKey, normalizePublicHost,
  reachabilityCommand, readJourney, restoreCommand, shellQuote, validateCloudPlan,
} from "../src/private-cloud.js";

const plan = { provider: "tencent", platform: "linux-x86_64", path: "existing", host: "93.184.216.34", prepared: true };
const release = "1.2.3-abcdefabcdef";
const now = 1_795_689_600_000;

test("public hosts normalize to the existing native IPv4 / IDNA DNS contract", () => {
  for (const [input, expected] of [
    ["93.184.216.34", "93.184.216.34"], [" OC.Example.com. ", "oc.example.com"],
    ["192.0.0.9", "192.0.0.9"], ["192.0.0.10", "192.0.0.10"],
    ["例子.中国", "xn--fsqu00a.xn--fiqs8s"], ["OC。Example．com", "oc.example.com"],
    [`${"a".repeat(63)}.example.com`, `${"a".repeat(63)}.example.com`],
  ]) assert.equal(normalizePublicHost(input), expected, input);
  for (const provider of Object.keys(cloudProviders)) {
    assert.equal(validateCloudPlan({ ...plan, provider }).host, plan.host);
  }
});

test("reject non-public IPs, IPv6, malformed DNS, URL components and shell / HTML payloads", () => {
  for (const host of [
    null, {}, 123, "", "localhost", "box", "box.local", "box.localhost", "box.internal",
    "0.0.0.0", "0.1.2.3", "10.0.0.1", "100.64.0.1", "127.0.0.1", "169.254.0.1",
    "172.16.0.1", "172.31.255.255", "192.168.1.1", "192.0.0.8", "192.0.2.1",
    "198.18.0.1", "198.51.100.1", "203.0.113.1", "224.1.1.1", "239.255.255.255",
    "240.1.1.1", "255.255.255.255", "192.88.99.1",
    "256.1.1.1", "93.184.216", "093.184.216.34", "2130706433", "0x08080808", "0x8.0x8.0x8.0x8",
    "::1", "2001:4860:4860::8888", "[2001:4860:4860::8888]",
    "https://oc.example.com", "oc.example.com:443", "oc.example.com/path", "user@oc.example.com",
    "oc.example.com?key=x", "oc.example.com#claim=x", "oc.example.com\\foo", "a b.example.com",
    "oc.example.com\nid", "oc.\u0000example.com", "oc.\u007fexample.com", "oc.example.com;id",
    "'oc.example.com'", "$(id).example.com", "`id`.example.com", "oc.example.com\"",
    "<script>.example.com", "oc%2eexample.com", "-bad.example.com", "bad-.example.com",
    "bad_label.example.com", "oc..example.com", "oc.example.com..", "oc.123",
    `${"a".repeat(64)}.example.com`, `${"abc.".repeat(70)}com`,
  ]) assert.throws(() => normalizePublicHost(host), undefined, String(host));
});

test("connection links carry only the validated origin and do not authenticate the client", () => {
  const links = connectionLinks(" OC.Example.com. ");
  assert.equal(links.origin, "https://oc.example.com");
  assert.equal(links.health, "https://oc.example.com/health/live");
  assert.equal(links.login, "https://oc.example.com/v1/auth/start");
  assert.equal(links.client, "contextoctopus://connect?origin=https%3A%2F%2Foc.example.com");
  const check = reachabilityCommand(plan.host);
  assert.match(check, /--connect-timeout 10 --max-time 30 'https:\/\/93\.184\.216\.34\/health\/live'/);
  assert.doesNotMatch(check, /--insecure|(?:^|\s)-k(?:\s|$)/);
});

test("restore command requires an absolute backup path and fresh destructive confirmation", () => {
  for (const path of ["/srv/backups/oc.zip", "/mnt/owner's backups/oc.zip", "/备份/oc-20261126.zip"]) {
    assert.equal(restoreCommand(path, true),
      `sudo contextoctopus restore --archive ${shellQuote(path)} --confirm && sudo contextoctopus status`);
    assert.throws(() => restoreCommand(path, false));
  }
  assert.equal(shellQuote("/mnt/owner's backups/oc.zip"), "'/mnt/owner'\\''s backups/oc.zip'");
  for (const path of ["", null, "oc.zip", "C:\\backup.zip", "/etc/../backup.zip", "/etc//backup.zip",
    "/a/./backup.zip", "/backup.zip\nid", "/a;id.zip", "/$(id).zip", "/`id`.zip", "/oc.tar", "/.zip/"]) {
    assert.throws(() => restoreCommand(path, true), undefined, String(path));
  }
  assert.throws(() => shellQuote("bad\nvalue"));
});

test("journey resumes only sanitized, unexpired browser-local progress, never secrets or live health", () => {
  let journey = createJourney(plan, release, now);
  assert.equal(journey.stage, "install");
  for (const stage of ["reach", "claim", "connect", "maintain"]) {
    journey = advanceJourney(journey, now);
    assert.equal(journey.stage, stage);
  }
  assert.throws(() => advanceJourney(journey));
  assert.throws(() => advanceJourney({ ...journey, stage: "unknown" }));
  assert.deepEqual(readJourney(JSON.stringify({ ...journey, token: "must-not-be-retained", archive: "/secret.zip" }), now), journey);
  assert.equal(journeyStorageKey, "oc.private-cloud-journey.v1");
  for (const changes of [
    { host: "localhost" }, { provider: "__proto__" }, { provider: ["tencent"] }, { platform: "windows-x64" }, { path: "template" },
    { stage: "ready_for_login" }, { error: "server said <html>…" }, { release: "';id;'" },
    { updatedAt: now - 15 * 24 * 60 * 60 * 1000 }, { updatedAt: now + 61_000 }, { prepared: false },
    { entry: "unknown" }, { entry: "install", release: null },
  ]) assert.equal(readJourney(JSON.stringify({ ...journey, ...changes }), now), null);
  for (const raw of ["null", "[]", "not-json", " ".repeat(2049), undefined]) assert.equal(readJourney(raw, now), null);
  const resume = createJourney(plan, null, now, "resume");
  assert.equal(resume.stage, "reach");
  assert.equal(resume.release, null);
  assert.deepEqual(readJourney(JSON.stringify(resume), now), resume);
  assert.equal(readJourney(JSON.stringify({ ...resume, stage: "install" }), now), null);
});
