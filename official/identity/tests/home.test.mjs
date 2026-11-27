import assert from "node:assert/strict";
import {
  chmodSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

import { FileHomeRepository } from "../dist/src/home/file-store.js";
import { HomeService } from "../dist/src/home/service.js";
import { seedInstance } from "./fixtures.mjs";

function fixture() {
  const directory = mkdtempSync(join(tmpdir(), "contextoctopus-home-"));
  chmodSync(directory, 0o700);
  let now = Date.parse("2026-10-30T08:00:00.000Z");
  let nonce = 0;
  const random = (size) => Buffer.alloc(size, ++nonce);
  const repository = new FileHomeRepository(directory);
  const service = new HomeService(repository, () => now, random);
  return {
    directory,
    repository,
    service,
    now() { return now; },
    advance(milliseconds) { now += milliseconds; },
    close() { rmSync(directory, { recursive: true, force: true }); },
  };
}

const identity = {
  issuer: "https://api.workos.com/",
  subject: "user_01J",
  email: "Builder@Example.com",
  displayName: "Private Builder",
};

test("official Home persists only a session digest and survives a restart", () => {
  const context = fixture();
  try {
    const signedIn = context.service.signIn(identity, 3600);
    assert.match(signedIn.token, /^home1\.[A-Za-z0-9_-]+$/);
    assert.equal(signedIn.account.email, "builder@example.com");

    const statePath = join(context.directory, "home-state.json");
    const raw = readFileSync(statePath, "utf8");
    assert.equal(raw.includes(signedIn.token), false);
    if (process.platform !== "win32") {
      assert.equal(statSync(statePath).mode & 0o777, 0o600);
      assert.equal(statSync(context.directory).mode & 0o777, 0o700);
    }

    const restarted = new HomeService(
      new FileHomeRepository(context.directory),
      () => Date.parse("2026-10-30T08:00:01.000Z"),
    );
    assert.deepEqual(restarted.authenticate(signedIn.token), signedIn.account);
  } finally {
    context.close();
  }
});

test("an official Account can bind a private Instance without merging its authority", () => {
  const context = fixture();
  try {
    const signedIn = context.service.signIn(identity, 3600);
    seedInstance(context.repository, signedIn.account.id, {
      id: "private-beijing-01",
      name: "My private brain",
      placement: "existing_server",
      cockpitPath: "/cockpit",
      version: "0.1.0",
    }, () => context.now());

    const home = context.service.home(signedIn.account.id, "preview");
    assert.equal(home.next_action, "open_cockpit");
    assert.equal(home.billing_mode, "preview");
    assert.deepEqual(home.instances.map((instance) => ({
      id: instance.id,
      plan: instance.plan_id,
      components: instance.enabled_components,
    })), [{
      id: "private-beijing-01",
      plan: "free",
      components: ["core", "projects", "work", "expert_teams"],
    }]);

    // The launch only names the destination; it never carries identity to the Instance.
    assert.deepEqual(context.service.cockpitLaunch(signedIn.account.id, "private-beijing-01"), {
      cockpitPath: "/cockpit",
    });

    const outsider = context.service.signIn({
      ...identity,
      subject: "user_03J",
      email: "outsider@example.com",
    }, 3600);
    assert.throws(
      () => context.service.cockpitLaunch(outsider.account.id, "private-beijing-01"),
      (error) => error.code === "instance_not_found" && error.status === 404,
    );

    context.advance(3_600_000);
    assert.equal(context.service.authenticate(signedIn.token), null);
  } finally {
    context.close();
  }
});

test("Component preferences are optimistic, owner-scoped, and never disable Core", () => {
  const context = fixture();
  try {
    const signedIn = context.service.signIn(identity, 3600);
    seedInstance(context.repository, signedIn.account.id, {
      id: "private-components-01",
      name: "Focused private brain",
      placement: "local",
      cockpitPath: "/cockpit",
      version: "0.1.0",
    }, () => context.now());
    const initial = context.service.home(signedIn.account.id, "preview").instances[0];
    assert.equal(initial.components_revision, 1);

    const updated = context.service.updateComponents(
      signedIn.account.id,
      initial.id,
      initial.components_revision,
      ["core", "projects"],
    );
    assert.deepEqual(updated.enabled_components, ["core", "projects"]);
    assert.equal(updated.components_revision, 2);
    assert.equal(updated.plan_id, "free");

    assert.throws(
      () => context.service.updateComponents(signedIn.account.id, initial.id, 1, ["core", "work"]),
      (error) => error.code === "components_changed" && error.status === 409,
    );
    assert.throws(
      () => context.service.updateComponents(signedIn.account.id, initial.id, 2, ["projects"]),
      (error) => error.code === "core_required" && error.status === 400,
    );
    assert.throws(
      () => context.service.updateComponents(signedIn.account.id, initial.id, 2, ["core", "unknown"]),
      (error) => error.code === "invalid_components" && error.status === 400,
    );

    const another = context.service.signIn({
      ...identity,
      subject: "user_02J",
      email: "other@example.com",
    }, 3600);
    assert.throws(
      () => context.service.updateComponents(another.account.id, initial.id, 2, ["core"]),
      (error) => error.code === "instance_not_found" && error.status === 404,
    );

    const restarted = new HomeService(new FileHomeRepository(context.directory));
    assert.deepEqual(
      restarted.home(signedIn.account.id, "preview").instances[0].enabled_components,
      ["core", "projects"],
    );
  } finally {
    context.close();
  }
});

test("Home state rejects identity collision, token reuse after logout, and disk tampering", () => {
  const context = fixture();
  try {
    const signedIn = context.service.signIn(identity, 3600);
    assert.throws(() => context.service.signIn({
      ...identity,
      subject: "a_different_verified_subject",
    }, 3600), /verified email belongs to another Account/);

    context.service.revoke(signedIn.token);
    assert.equal(context.service.authenticate(signedIn.token), null);

    const statePath = join(context.directory, "home-state.json");
    const state = JSON.parse(readFileSync(statePath, "utf8"));
    state.accounts[0].displayName = "Tampered";
    writeFileSync(statePath, `${JSON.stringify(state)}\n`, { mode: 0o600 });
    assert.throws(() => new FileHomeRepository(context.directory), /checksum mismatch/);
  } finally {
    context.close();
  }
});

test("official server never couples to an Instance's OC App", () => {
  const source = readFileSync(new URL("../src/server.ts", import.meta.url), "utf8");
  const callback = source.slice(
    source.indexOf('path === "/api/auth/callback"'),
    source.indexOf('path === "/api/auth/logout"'),
  );
  // WorkOS callback establishes only the official session and returns.
  assert.match(callback, /HOME\.signIn/);
  assert.match(callback, /homeSessionCookie\(/);
  assert.doesNotMatch(source, /identity-session/);
  assert.doesNotMatch(source, /\boc_session\b|sessionCookie\(admitted/);
  assert.doesNotMatch(source, /ensureConfiguredInstance|bootstrapInstance/);
  assert.doesNotMatch(source, /OC_APP_BASE_URL|accountRequest|fetchOcApp/);
  assert.doesNotMatch(source, /native-auth|NativeAuth/);
  assert.doesNotMatch(source, /\.assertion\(/);
  // Opening a Cockpit always hands over to the Instance's own login.
  const open = source.slice(source.indexOf("cockpitOpen = path.match"), source.indexOf('"/api/home/identity-handoff/keys"'));
  assert.match(open, /HOME\.cockpitLaunch/);
  assert.match(open, /cockpitStartUrl\(/);
  assert.doesNotMatch(open, /set-cookie/);
});
