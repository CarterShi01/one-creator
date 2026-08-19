# P4 · 降级与负例(铁律 9 的执行体)

| | |
|---|---|
| **层** | L5 全景 · 韧性层 |
| **臂** | ① 浏览器 · ④ Zone-0 裁判 · `lib/brain-gate.mjs`(可掐断的真脑代理) |
| **花费** | 零(不调模型) |
| **状态** | ✅ 2026-08-05 首份基线 **3/0 全绿** |

## 为什么需要这一层

验证面第②档「红绿例」立的规矩是:validator 不只要放行合法声明,**还必须拒绝反例**。
但那条纪律至今**只在 validator 上执行了,没在系统级不变量上执行** —— 而设计文档里
写着一堆「必须…不得…」,每一条都是现成的负例题目,且大概率零覆盖。

**做法一律是:故意把东西弄坏,看它是不是老实说坏了。**

| 不变量 | 出处 | 覆盖在 |
|---|---|---|
| 隧道断掉必须报错,不得回落上一份快照 | `design/cockpit-layout.md` | P0_NO_STALE(接口层)+ `P4_UI_SHOWS_ERROR`(屏幕层) |
| Gateway 不可达必须明说,不得降级成本地假答 | `design/agent-relay.md` §0 | `P4_RELAY_HONEST` |
| 准入拉不到就拒,不是放行(fail-closed) | `team/core/skills/oc-user-dimension.md` · admission | `P4_ADMISSION_FAIL_CLOSED` |
| 认不出身份 = 匿名 | `team/core/skills/oc-user-dimension.md` | P2 |
| 缓存按 principal 分键 | `design/cockpit-layout.md` | P2 |

## 两个把"假红"变成"真绿"的细节

1. **panel 快照缓存 TTL = 60s**(`server.ts::SNAPSHOT_TTL_MS`)。TTL **之内**返回上一份
   是设计如此,不是"回落陈快照"。第一版只等 2s 就重载 → 拿到合法缓存却判成「UI 吞掉了故障」。
   要测的是 TTL **之外**那一档:缓存过期、脑仍不可达,这时才必须报错。
2. **中继起 run 的字段是 `message`**,不是 `input`(`panel/src/agent.ts::acceptAgentStart`)。
   用错字段只会拿到 400 `invalid_agent_start`,测不到降级行为。

## `P4_UI_SHOWS_ERROR` 顺带证实的事

它 pass 时抓到的屏幕文字是:

> 快照拉取失败 / **`internal`** — brain unreachable: connect failed (UND_ERR_SOCKET) /
> 面板只投影不持真…

—— UI 层如实报错(不变量成立),但那句 `internal` 正是 P0_UNREACHABLE_SHAPE 那条缺陷
在人眼前的样子:`/api/cockpit` 漏了 `503 / brain_unreachable` 映射。**两条断言互为佐证。**

## 跑

```bash
./p4-degradation/journey.sh
```
