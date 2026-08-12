import { expect, test } from "@playwright/test";

/**
 * End-to-end tests for a user-table-backed member.
 *
 * Division of labor with the file that tests an authenticated non-founder's
 * capability parity with the founder: this file tests three things specific
 * to the user-table login path — login goes through the private-side user
 * table (the public machine cannot read that table, only ask the private
 * side), with authorized projects coming from the project declaration
 * layer's members field rather than an env-config copy requiring a restart
 * to change; a shared project shows other people's work with an ownership
 * badge, so it can be told apart at a glance; and a personal key can be
 * self-issued, with its plaintext shown exactly once.
 *
 * Both login paths are kept: the env-based one stays for one version cycle
 * as a rollback path, and it needs its own test coverage too.
 *
 * Two assertions in this file are reversed from what they used to check
 * (the panel no longer scopes the snapshot itself; a POST is no longer
 * rejected by identity), each explained in place — do not read these as the
 * tests being loosened.
 */

async function loginMember(page: import("@playwright/test").Page) {
  await page.goto("/");
  await page.getByLabel("用户名").fill("bob");
  await page.getByLabel("密码").fill("member-test-password");
  await page.getByRole("button", { name: "进入" }).click();
  // must wait for the page to actually land before continuing — clicking
  // submit only fires the request, and a fetch before the cookie lands
  // returns a null principal, which looks like a rejected login but is
  // actually a race. Waiting for something that only renders post-login is
  // more reliable than a fixed timeout
  await expect(page.getByRole("navigation", { name: "主导航" })).toBeVisible();
}

test("① member 经用户表登录,授权项目来自声明层 members", async ({ page }) => {
  await loginMember(page);

  const me = await page.evaluate(async () => (await fetch("/api/me")).json());
  expect(me.principal).toEqual({ kind: "partner", id: "bob" });

  const cockpit = await page.evaluate(async () => (await fetch("/api/cockpit")).json());
  const serialized = JSON.stringify(cockpit);
  expect(serialized).toContain("shared-public");

  /*
   * An earlier assertion that a private-listed fixture should not appear
   * for this user is reversed.
   *
   * It used to verify the panel-side scoping layer, which has since
   * collapsed to an identity function — scoping lives in exactly one place
   * now, the private side scoping a snapshot by principal. This file's mock
   * brain does not simulate that at all, returning the same full payload to
   * everyone, so asserting "cannot see" here would only prove something
   * about the mock. Real cross-user isolation is asserted on the private
   * side. This instead pins the semantics: the panel is a passthrough, not
   * a second gate.
   */
  expect(serialized, "panel 应原样透传大脑给的快照").toContain("listed-private");
});

test("② 共享项目里看得见别人的活,且带归属徽标", async ({ page }) => {
  await loginMember(page);

  const cockpit = await page.evaluate(async () => (await fetch("/api/cockpit")).json());
  const shared = cockpit.workitems?.find((w: { title: string }) => w.title === "shared workitem");
  expect(shared).toBeTruthy();
  // created_by must stay present — "view only, cannot claim" requires
  // first being able to tell whose work it is
  expect(shared.created_by).toBeTruthy();
  expect(String(shared.created_by.href)).toContain("founder");

  /*
   * A member's POST is no longer rejected by identity.
   *
   * The old assertion expected an identity-tiered 403 — capability
   * splitting that no longer exists now that authenticated means full
   * capability. This action now reaches business validation instead (the
   * mock returns a 400), never blocked by an identity gate. The criterion
   * is therefore that no identity-rejection error code appears at all.
   */
  const denied = await page.evaluate(async () => {
    const res = await fetch("/api/board/action", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ action: "kanban.complete", board: "shared-public/wi_shared-work", task_id: "1", run_id: 11 }),
    });
    return { status: res.status, body: await res.json() };
  });
  expect(JSON.stringify(denied.body)).not.toContain("partner_read_only");
  expect(denied.status).not.toBe(403);
});

test("③ 我的手:自助签发,明文只显示一次,可撤销", async ({ page }) => {
  await loginMember(page);

  // the ledger starts empty and never carries token material
  const empty = await page.evaluate(async () => (await fetch("/api/hands")).json());
  expect(empty.hands).toEqual([]);

  const issued = await page.evaluate(async () => {
    const res = await fetch("/api/hands", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ label: "mac-air", engine: "cc" }),
    });
    return res.json();
  });
  expect(issued.ok).toBe(true);
  expect(issued.token_shown_once).toBe(true);
  // the install command carries the token — its one and only plaintext exit
  expect(issued.install_command).toContain("one-time-token-abc123");

  // every subsequent listing never carries that plaintext again — once closed, it's gone
  const listed = await page.evaluate(async () => (await fetch("/api/hands")).json());
  expect(JSON.stringify(listed)).not.toContain("one-time-token-abc123");
  expect(listed.hands.map((h: { label: string }) => h.label)).toEqual(["mac-air"]);

  const revoked = await page.evaluate(async () => {
    const res = await fetch("/api/hands/mac-air", { method: "DELETE" });
    return { status: res.status, body: await res.json() };
  });
  expect(revoked.status).toBe(200);
  // honestly states the propagation delay — without it, a person would
  // click, immediately test, find it still works, and assume revocation failed
  expect(revoked.body.note).toContain("60");

  const after = await page.evaluate(async () => (await fetch("/api/hands")).json());
  expect(after.hands).toEqual([]);
});

test("④ 激活页:错码与对码的两条路都走得通", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /我有一个邀请码/ }).click();

  await page.getByLabel("邀请码").fill("wrong-code");
  await page.getByLabel("设定密码(至少 8 位)").fill("new-password-123");
  await page.getByLabel("再输一次").fill("new-password-123");
  await page.getByRole("button", { name: "激活并进入" }).click();
  // wrong code, expired, and already-used are all collapsed on the private
  // side into one invalid_invite response, avoiding an existence oracle,
  // and the frontend gives one message too — the remedy is identical in
  // all three cases: ask whoever issued it for a new one
  await expect(page.getByRole("alert")).toContainText("邀请码无效");

  await page.getByLabel("邀请码").fill("good-invite-code");
  await page.getByLabel("设定密码(至少 8 位)").fill("new-password-123");
  await page.getByLabel("再输一次").fill("new-password-123");
  await page.getByRole("button", { name: "激活并进入" }).click();
  const me = await page.evaluate(async () => (await fetch("/api/me")).json());
  expect(me.principal.id).toBe("bob");
});
