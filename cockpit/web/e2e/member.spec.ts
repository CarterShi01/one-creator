import { expect, test } from "@playwright/test";

/**
 * member(用户表背书的成员)端到端 —— 实施计划 W0/W4/W5。
 *
 * 与 `authenticated-nonfounder.spec.ts` 的分工(那份原名 `partner.spec.ts`,随 ADR 0091
 * 改名):那份验**已认证非创始人的能力与创始人无差**;这份验**新用户表腿**下三件事:
 *
 *   ① 登录经私域用户表(公网机读不到那份表,只能问大脑),授权项目来自
 *      项目声明层的 `members` —— 不再是 env 里那份要重启才能改的副本;
 *   ② 共享项目里**看得见别人的活**,且带归属徽标(要先看得出这是谁的);
 *   ③ 「我的手」能自助签发,且明文**只显示一次**。
 *
 * 两份都保留:env 腿要留一个版本周期作为回滚路径,它也得有测试守着。
 *
 * ⚠️ ADR 0091 之后本文件有两处断言**方向翻转**(panel 不再自己裁快照、POST 不再按身份拒),
 * 各自在原地写明了理由 —— 别当成"测试被放宽了"。
 */

async function loginMember(page: import("@playwright/test").Page) {
  await page.goto("/");
  await page.getByLabel("用户名").fill("bob");
  await page.getByLabel("密码").fill("member-test-password");
  await page.getByRole("button", { name: "进入" }).click();
  // ⚠️ 必须等页面真的进来再往下走 —— 点完「进入」只是把请求发出去了,`/api/me` 若在
  //    cookie 落地前发出会拿到 `principal: null`,而那看起来像"登录被拒",
  //    实际是竞态。`partner.spec.ts` 里同一个坑已经踩过并留了注释,这份漏了同步点。
  //    等一个只有登录后才渲染的东西,比 `waitForTimeout` 稳。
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
   * ★ ADR 0091 起,原来那条「listed-private 不该出现在 bob 身上」**翻转**了。
   *
   * 它验的是 panel 侧 `scopeCockpit()` 的裁剪,而那层已塌成恒等 —— 裁剪回到唯一的一处:
   * 私域出快照时按 principal 裁(`app/snapshot.py`)。本文件的 mock brain
   * **不模拟那个**,它对谁都返回同一整份,所以这里断言"看不到"只能证明 mock 的行为。
   *
   * 跨用户隔离的真断言在私域侧(`selftest_recall_scope` / `selftest_scope_exhaustive` /
   * `selftest_store_scope`)。这里改为钉住语义:**panel 是透传,不是第二个闸。**
   */
  expect(serialized, "panel 应原样透传大脑给的快照").toContain("listed-private");
});

test("② 共享项目里看得见别人的活,且带归属徽标", async ({ page }) => {
  await loginMember(page);

  const cockpit = await page.evaluate(async () => (await fetch("/api/cockpit")).json());
  const shared = cockpit.workitems?.find((w: { title: string }) => w.title === "shared workitem");
  expect(shared).toBeTruthy();
  // ★ `created_by` 必须留着 —— 「只能看不能领」要先看得出这是谁的活。
  //   W5 之前这个字段对 partner 是被置 null 的。
  expect(shared.created_by).toBeTruthy();
  expect(String(shared.created_by.href)).toContain("founder");

  /*
   * ★ ADR 0091:member 的 POST **不再按身份拒**。
   *
   * 原断言是 `403 partner_read_only` —— 那是能力分级,而 0091 之后「已认证 = 全能力」。
   * 现在这条动作会走到业务校验(mock 返回 400),而**不是**被身份闸挡下。
   * 判据因此改成:**错误里不能再出现按身份拒的错误码**。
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

  // 台账初始为空,且**永不**含 token 材料。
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
  // 装机命令里有 token;它是这段明文的**唯一**出口。
  expect(issued.install_command).toContain("one-time-token-abc123");

  // ★ 之后的任何一次列表都**不再**含那段明文 —— 关掉就没了。
  const listed = await page.evaluate(async () => (await fetch("/api/hands")).json());
  expect(JSON.stringify(listed)).not.toContain("one-time-token-abc123");
  expect(listed.hands.map((h: { label: string }) => h.label)).toEqual(["mac-air"]);

  const revoked = await page.evaluate(async () => {
    const res = await fetch("/api/hands/mac-air", { method: "DELETE" });
    return { status: res.status, body: await res.json() };
  });
  expect(revoked.status).toBe(200);
  // 如实说出生效延迟 —— 不说的话人会点完立刻去试、发现还能用,以为撤销没生效。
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
  // 错码 / 过期 / 已用过在私域已收敛成同一个 invalid_invite(不给存在性 oracle),
  // 前端也只给一句话 —— 三种情况的补救动作恰好相同:找发码的人要一张新的。
  await expect(page.getByRole("alert")).toContainText("邀请码无效");

  await page.getByLabel("邀请码").fill("good-invite-code");
  await page.getByLabel("设定密码(至少 8 位)").fill("new-password-123");
  await page.getByLabel("再输一次").fill("new-password-123");
  await page.getByRole("button", { name: "激活并进入" }).click();
  const me = await page.evaluate(async () => (await fetch("/api/me")).json());
  expect(me.principal.id).toBe("bob");
});
