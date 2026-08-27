import { expect, test } from "@playwright/test";

/**
 * What an authenticated, non-founder user can do in the cockpit.
 *
 * This spec's contract changed once — what the earlier version guarded, and
 * where it went:
 *
 * It used to guard "a non-founder is a restricted identity": authorized
 * projects only, every POST returning 403, notes and the agent relay
 * founder-only, several channels cut from the left column.
 *
 * That was retired wholesale — authentication is now the only permission
 * boundary, and authenticated users carry no capability difference between
 * them. But the concerns behind those old assertions were not voided, only
 * relocated: "A cannot see B's things" moved to the private side, where a
 * snapshot is scoped by principal and filtered at the row level, guarded
 * exhaustively by a private-side selftest — the cockpit-side scoping
 * function is a second implementation of the same rule, now collapsed to an
 * identity function; what was removed is the redundant layer, not the
 * boundary. "An unauthenticated caller gets nothing" still holds, see the
 * last case in this file.
 *
 * So this file now asserts the new contract: authenticated means full
 * capability, with data scoped by the private side. Several assertions are
 * deliberately reversed from what they used to check (what used to assert
 * "cannot see" now asserts "the panel passes it through unchanged"), each
 * documented in place.
 *
 * The mock brain used here does not simulate scoping a snapshot by
 * principal — it returns the same full payload to everyone. So this file
 * cannot test cross-user isolation; that is tested on the private side. What
 * this file tests is that the cockpit no longer adds its own identity-based
 * filtering layer, and no longer rejects actions by identity.
 */

async function login(page: import("@playwright/test").Page) {
  await page.goto("/");
  await page.getByLabel("用户名").fill("alice");
  await page.getByLabel("密码").fill("partner-test-password");
  await page.getByRole("button", { name: "进入" }).click();
  // wait for the page to actually land — clicking submit only fires the
  // request; a fetch before the cookie lands gets a 401, which looks like a
  // rejected login but is actually a race
  await expect(page.getByRole("navigation", { name: "主导航" })).toBeVisible();
}

test("已认证非创始人:能力与创始人无差(ADR 0091 §1)", async ({ page }) => {
  await login(page);

  const me = await page.evaluate(async () => (await fetch("/api/me")).json());
  // kind is kept — its only remaining use is gating token issuance, no
  // longer deciding what the UI shows or which actions are rejected — so
  // this still asserts it is present
  expect(me.principal).toEqual({ kind: "partner", id: "alice" });

  // The refactored top level is task-oriented. Domain objects remain available
  // to every authenticated identity under Space, without restoring four
  // competing global navigation entries.
  // Reversed from a zero-count assertion: the restricted-view list and its
  // three copies in other components were removed — those four copies used
  // to drift out of sync with each other, producing a left-column entry
  // that was always a guaranteed 403 when clicked. Four copies collapsed to
  // zero, so that gap can no longer occur
  const nav = page.getByRole("navigation", { name: "主导航" });
  await expect(nav.getByRole("button", { name: /^空间/ })).toBeVisible();
  await nav.getByRole("button", { name: /^空间/ }).click();
  for (const label of [/^项目/, /^目标/, /^团队/, /^基础设施/]) {
    await expect(nav.getByRole("button", { name: label })).toBeVisible();
  }

  // write affordance: used to assert absence, now asserts presence.
  //
  // do not assert the intent-composer radio group — that whole block does
  // not render when the composer is closed by default, true for a founder
  // too. Using it as the criterion for write access would always read
  // zero, an assertion that looks meaningful but is vacuously true (the
  // original spec's zero-count assertion was a false green this way).
  //
  // use instead the entry point actually gated by identity: the command
  // palette's "note to brain" action, wired to a callback that used to be
  // undefined for a non-founder and is now given unconditionally
  await page.keyboard.press("ControlOrMeta+p");
  const palette = page.getByRole("dialog", { name: "命令面板" });
  await expect(palette).toBeVisible();
  await expect(palette.getByRole("button", { name: /记一条到大脑/ })).toBeVisible();
});

test("写动作不再按身份拒(partner_read_only 已删)", async ({ page }) => {
  await login(page);

  // these three used to each assert a 403 identity rejection. Now none of
  // them should be rejected by identity — a failure can only come from a
  // business rule in the mock's response, never from an identity check
  const cases: Array<[string, Record<string, unknown>]> = [
    ["/api/intent", { target: "memory", slug: "shared-public", content: "now allowed" }],
    ["/api/work-items", { title: "now allowed" }],
    ["/api/board/action", { action: "board.cancel", board: "shared-public/wi_shared-work", task_id: "1", reason: "probe" }],
  ];
  for (const [path, body] of cases) {
    const out = await page.evaluate(async ([p, b]) => {
      const r = await fetch(p as string, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(b),
      });
      return { status: r.status, body: await r.text() };
    }, [path, body] as [string, Record<string, unknown>]);
    expect(out.body, `${path} 不该再出现按身份拒的错误码`).not.toContain("partner_read_only");
  }
});

test("笔记正文与 agent 中继对已认证用户开放(两处 founder_only 已删)", async ({ page }) => {
  await login(page);

  // note bodies used to be founder-only, on the grounds that a non-founder
  // was a restricted identity; there is no longer a restricted identity,
  // and notes are a shared knowledge base
  const notebook = await page.evaluate(async () => {
    const r = await fetch("/api/notebook/read?path=daily/README.md");
    return { status: r.status, body: await r.text() };
  });
  expect(notebook.body).not.toContain("founder_only");

  // the agent relay used to be entirely founder-only, on the grounds that
  // it can start a backend run with shell access. Now authenticated means
  // full capability, and starting a backend run is part of that
  const relay = await page.evaluate(async () => {
    const r = await fetch("/api/agent/runs", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ message: "现在系统怎么样?" }),
    });
    return { status: r.status, body: await r.text() };
  });
  expect(relay.body).not.toContain("founder_only");
});

test("座舱不再二次裁剪 —— 权威查询已按 principal 限定", async ({ page }) => {
  await login(page);

  const cockpit = await page.evaluate(async () => (await fetch("/api/space")).json());
  const serialized = JSON.stringify(cockpit);
  expect(serialized).toContain("shared-public");

  /*
   * The most significant reversal, documented in full:
   *
   * The original assertion checked that a set of marker fixtures were
   * absent from the snapshot, verifying the cockpit-side scoping layer.
   * That layer is now an identity function, and the panel passes the
   * snapshot through unchanged, so those markers now appear.
   *
   * This is not deleting isolation, it is moving it back to its one
   * rightful place. What actually decides what a person can see is the
   * principal used when the private side builds a snapshot, and this
   * file's mock brain does not simulate that at all — it returns the same
   * full payload to everyone. Asserting "cannot see" here would only prove
   * something about the mock, not about the product's isolation.
   *
   * The real isolation assertions live on the private side: a selftest
   * that another user's board is unreachable even knowing its card id, an
   * exhaustive selftest that every tool passes the scope gate, and a
   * selftest that memory/records/sessions are partitioned per user.
   *
   * This assertion stays here to pin down the semantics: the panel is a
   * passthrough, not a second gate. If anyone ever adds another filtering
   * layer on the panel side, this will fail — which is exactly the point,
   * since that would recreate an unwanted second source of truth.
   */
  expect(serialized, "panel 应原样透传大脑给的快照,不再自己裁一遍")
    .toContain("listed-private");
});

test("★ 未认证仍是零权(0091 之后仅剩的两条不变量之一)", async ({ page }) => {
  await page.goto("/");
  // hitting a protected endpoint without logging in — an unrecognized
  // caller is anonymous, never the founder; this rule is unchanged
  const anon = await page.evaluate(async () => {
    const r = await fetch("/api/space");
    return { status: r.status, body: await r.text() };
  });
  expect([401, 403]).toContain(anon.status);
  expect(anon.body).not.toContain("shared-public");
});
