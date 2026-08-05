# P0 · 三面同真(全景层 L5 冒烟)

| | |
|---|---|
| **层** | L5 全景(多入口穿插) |
| **臂** | ① 浏览器(真前端 + 真 panel + 真脑)· ④ Zone-0 裁判(`:8932` / `:8930`) |
| **花费** | **零**(不调任何模型) |
| **依赖** | `CAP_COCKPIT` · `CAP_THIN` · `CAP_BROWSER` · `CAP_PUBLIC` |
| **状态** | ✅ 首份基线 2026-08-05:**5 pass / 1 fail**,红的那条是产品缺陷非 harness 问题 |

## 目标(顺序不能反)

1. **证明 harness 自己通** —— 浏览器臂、两个 MCP 面、Zone-0 裁判能在一条时间线上合作。
   P0 是后面 P1–P4 的地基,它不绿就别往上盖。
2. **顺带抓投影漂移** —— 同一批卡,人在屏幕上看到的 / 座舱面返回的 / thin 面返回的,
   必须讲同一个故事,且 thin 那一份必须**更少**。

## 为什么不打公网座舱的登录态

公网座舱(`oc.enjoyapier.cloud`)的登录口令住在**北京暴露机**的 `.env` 里,核心机没有,
全景层也不该去撬那扇门。所以拆成两半:

- **带登录态的那一半**在本机跑(`lib/live-panel.sh`):同一份构建产物 + 同一个真脑,
  只把登录换成自签口令。被测的「前端 ↔ panel ↔ 真脑」与公网机上跑的是同一条链。
- **公网那一跳**由 `P0_ANON_NOT_FOUNDER` 只读覆盖:不登录,验它不冒充创始人。

## 断言

| 步骤 | oracle_kind | 验什么 |
|---|---|---|
| `P0_PANEL_LIVE` | deterministic | 面板连的是**真脑**不是 fixture:快照 <900s 前生成 + `sources` 含 kanban 等真实源。**这是后面所有断言的地基** —— 若面板在读 fixture,"三面一致"只证明了两份假数据长得一样 |
| `P0_CARDS_AGREE` | deterministic | 屏幕上每张卡都在权威面**存在**(抽查 12 张)。方向是**单向包含**:屏幕那版经过投影裁剪,要求相等会把正常投影当漂移;真正的漂移只有一种形状 —— **凭空卡** |
| `P0_THIN_BLIND` | deterministic | thin `:8930` 对整板视图拒绝,或严格更少(ADR 0011 手失明) |
| `P0_ANON_NOT_FOUNDER` | deterministic | **真公网**未登录 = 匿名。CLAUDE.md:「认不出身份 = 匿名,不是创始人」 |
| `P0_NO_STALE` | deterministic | 断链后**不端出陈快照**(热形态:断链前已成功取过一份) |
| `P0_UNREACHABLE_SHAPE` | deterministic | 断链错误形状应为 `503 / brain_unreachable` |

### 为什么 `P0_CARDS_AGREE` 用三个通道

`kanban_card` 要 `board` 才肯答(「不静默退回全局看板,以免串项目」——它是对的)。
卡号→板 的映射从**大脑自己的 HTTP 快照**取,与 panel 那条路无关。于是这一条同时用了
三个独立通道:**DOM(经 panel)· 大脑 HTTP · MCP 工具面** —— 这正是铁律 7「跨面写读分离」
的读侧形态。

### 为什么 `P0_NO_STALE` 要「热形态」

`design/cockpit-layout.md` 立的是:*隧道断掉时报错,不回落到上一份快照*。这条有冷热两态,
只测冷的证不了它:

- **冷**:从没拿到过快照就断 → 报错(容易,把 `OC_BRAIN_URL` 指到死端口即可);
- **热**:**已经成功拿过一份**之后大脑断了 → 仍须报错,不许把手里那份端出来。
  ← 真正危险的是这一种,需要一个「先通、后断」的大脑 = `lib/brain-gate.mjs`。

## 首份基线的那一条红(产品缺陷,已上报)

`P0_UNREACHABLE_SHAPE` fail:断链后 `/api/cockpit` 回 **`500 internal`**,而非文档与
其余路由一致的 **`503 brain_unreachable`**。

`panel/src/server.ts` 里有 **10 处**把 `TunnelUnreachable` 映射成 503 —— `/api/board/card`、
`/api/cron/*`、`/api/notebook/read`、`/api/agent/*` 全都有;**唯独 `/api/cockpit`
(座舱主数据路由)没有 try/catch**。核心不变量没破(它确实没端陈数据),
但前端因此分不清「脑不可达」与「未知错误」,故障叙述会错。

**归属:dev · 修法:给 `/api/cockpit` 补上与其余十处同款的 `TunnelUnreachable → 503` 映射。**

## 跑

```bash
./p0-tri-surface/journey.sh                     # 全部
./p0-tri-surface/journey.sh --only P0_NO_STALE  # 单条
```

产物:`e2e/report/panorama/p0-<ts>/`(results.jsonl · panel.log · vite.log · brain-snapshot.json)。
