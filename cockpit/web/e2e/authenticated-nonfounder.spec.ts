import { expect, test } from "@playwright/test";

/**
 * 已认证的**非创始人**用户在座舱里能做什么(ADR 0091 之后的契约)。
 *
 * ## 这份 spec 换过一次契约 —— 原来那份守的是什么、去哪了
 *
 * 它原名 `partner.spec.ts`,守的是「partner 是受限身份」:只看授权项目、
 * 任何 POST 一律 `403 partner_read_only`、笔记与 agent 中继 founder-only、
 * 左栏砍掉目标/团队/基建/接入/笔记。
 *
 * **ADR 0091 把那套整体退役了** —— 认证是唯一的权限边界,已认证用户之间没有能力差。
 * 但那些断言背后的关注点**没有作废,是换了承载**:
 *
 *   · 「A 看不到 B 的东西」→ 搬到**私域**:`app/snapshot.py` 按 principal 出快照、
 *     `kernel/boundary/scope.py` 归属行级过滤,由 `selftest_scope_exhaustive.py` **穷举**守着。
 *     座舱侧那份 `scopeCockpit()` 是同一条规则的**第二份实现**,已塌成恒等 ——
 *     删的是纵深,不是边界。
 *   · 「未认证的什么都拿不到」→ 仍在,见本文件最后一条。
 *
 * 所以本文件现在断言**新契约**:已认证 = 全能力,数据由私域裁。断言方向因此有几处
 * **刻意翻转**(原来断言"看不到"的,现在断言"panel 原样透传"),每处都在原地写明理由。
 *
 * ⚠️ 这里的 mock brain(`mock-partner-brain.mjs`)**不模拟按 principal 出快照** ——
 * 它对谁都返回同一整份。所以本文件测不了跨用户隔离,那条在私域侧测。
 * 本文件测的是:**座舱不再自己加一层身份裁剪,也不再按身份拒动作。**
 */

async function login(page: import("@playwright/test").Page) {
  await page.goto("/");
  await page.getByLabel("用户名").fill("alice");
  await page.getByLabel("密码").fill("partner-test-password");
  await page.getByRole("button", { name: "进入" }).click();
  // 等页面真的进来 —— 点完「进入」只是把请求发出去了;cookie 落地前 fetch 会拿到 401,
  // 而 401 看起来像"登录被拒",实际是竞态。
  await expect(page.getByRole("navigation", { name: "主导航" })).toBeVisible();
}

test("已认证非创始人:能力与创始人无差(ADR 0091 §1)", async ({ page }) => {
  await login(page);

  const me = await page.evaluate(async () => (await fetch("/api/me")).json());
  // `kind` **保留**(0091 §6.4.1)—— 唯一剩余用途是给 token 签发把门,
  // 不再决定 UI 摆什么、也不再决定哪些动作被拒。所以这里仍断言它在。
  expect(me.principal).toEqual({ kind: "partner", id: "alice" });

  // ── 频道:原来砍掉的那几个,现在都该在 ────────────────────────────────────
  // 原断言是 `toHaveCount(0)`。翻转的理由:`PARTNER_VIEWS` 及其在
  // LeftRail / Shell / palette 的三处副本已随 0091 删除 —— 而那四处曾漂过两处,
  // 造成"左栏摆着一个点进去必然 403 的入口"。四处塌成零处,那个洞不再可能出现。
  const nav = page.getByRole("navigation", { name: "主导航" });
  for (const label of [/^项目/, /^目标/, /^团队/, /^基础设施/]) {
    await expect(nav.getByRole("button", { name: label })).toBeVisible();
  }

  // ── 写面 affordance:原来断言不存在,现在断言存在 ──────────────────────────
  //
  // ⚠️ 不要断言 `radio[name="修改系统"]` —— 那两个 radio 属于 `IntentComposer`,
  //    它默认关闭时整块不渲染,**创始人也一样**。拿它当"有没有写权"的判据会永远为 0,
  //    是一条看起来在测、实际恒真的断言(原 spec 的 `toHaveCount(0)` 正是这么假绿的)。
  //
  // 改用真正由身份控制的那个入口:⌘P 里的「记一条到大脑」。它挂在 `onCompose` 上,
  // 而 `onCompose` 此前是 `partner ? undefined : …` —— 0091 之后无条件给。
  await page.keyboard.press("ControlOrMeta+p");
  const palette = page.getByRole("dialog", { name: "命令面板" });
  await expect(palette).toBeVisible();
  await expect(palette.getByRole("button", { name: /记一条到大脑/ })).toBeVisible();
});

test("写动作不再按身份拒(partner_read_only 已删)", async ({ page }) => {
  await login(page);

  // 原来这三条各断言 `403 partner_read_only`。现在它们**不该**再因身份被拒 ——
  // 失败只可能来自业务规则(mock 的响应),不可能是 `partner_read_only`。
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

  // ADR 0090 当时把笔记正文设成 founder-only,理由是"partner 是受限身份";
  // 0091 之后不存在受限身份,笔记是共享的知识底座。
  const notebook = await page.evaluate(async () => {
    const r = await fetch("/api/notebook/read?path=daily/README.md");
    return { status: r.status, body: await r.text() };
  });
  expect(notebook.body).not.toContain("founder_only");

  // agent 中继原来整面 founder-only(理由:"能起一个有 shell 权限的后台 run")。
  // 0091 之后**已认证 = 全能力**,起后台 run 正是全能力的一部分。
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

test("座舱不再自己裁快照 —— 裁剪在私域(scopeCockpit 已塌成恒等)", async ({ page }) => {
  await login(page);

  const cockpit = await page.evaluate(async () => (await fetch("/api/cockpit")).json());
  const serialized = JSON.stringify(cockpit);
  expect(serialized).toContain("shared-public");

  /*
   * ★ 方向翻转里最关键的一条,原地写明为什么:
   *
   * 原断言是「快照里**不含** listed-private / other-secret / founder-secret-* 等 17 个标记」,
   * 验的是 `scopeCockpit()` 这层裁剪。0091 之后那层是恒等函数,panel **原样透传**,
   * 于是这些标记会出现。
   *
   * **这不是把隔离删了,是把它移回唯一的一处。** 真正决定"这个人能看到什么"的是私域
   * 出快照时的 principal(`app/snapshot.py`),而本文件的 mock brain 压根不模拟
   * 那个 —— 它对谁都返回同一整份。在这里断言"看不到"只能证明 mock 的行为,证不了产品的隔离。
   *
   * 隔离的真断言在私域:
   *   · `selftest_recall_scope.py`     别人的活板知道卡号也进不去
   *   · `selftest_scope_exhaustive.py` 每个工具都过闸(穷举)
   *   · `selftest_store_scope.py`      记忆/记录/会话按用户分家
   *
   * 这条留在这里是为了**钉住语义**:panel 是透传,不是第二个闸。
   * 哪天有人在 panel 侧又加一层裁剪,这条会红 —— 那正是不想要的"第二份真相"。
   */
  expect(serialized, "panel 应原样透传大脑给的快照,不再自己裁一遍")
    .toContain("listed-private");
});

test("★ 未认证仍是零权(0091 之后仅剩的两条不变量之一)", async ({ page }) => {
  await page.goto("/");
  // 不登录直接打受保护端点。「认不出身份 = 匿名,不是创始人」—— 这条一个字没改。
  const anon = await page.evaluate(async () => {
    const r = await fetch("/api/cockpit");
    return { status: r.status, body: await r.text() };
  });
  expect([401, 403]).toContain(anon.status);
  expect(anon.body).not.toContain("shared-public");
});
