# P1 · 一张卡的完整生命周期(全景层主场景)

| | |
|---|---|
| **层** | L5 全景 |
| **臂** | ① 浏览器 · ③ 远程不可信手(codex@thin `:8930`)· ④ Zone-0 裁判 · 文件系统(产物对账) |
| **花费** | 一次 codex exec(真模型) |
| **依赖** | `CAP_COCKPIT` · `CAP_THIN` · `CAP_BROWSER` |
| **状态** | ✅ 2026-08-05 首份基线 **6/0 全绿** |

## 这条为什么是 L5 的存在证明

每一跳都**换一个面去验**:

```
落卡 → 座舱面(MCP :8932)          验:屏幕上看得见       ← 换面
干活 → 远程手(codex on thin :8930) 验:屏幕上状态变了     ← 换面
收口 → 权威面(MCP :8932)          验:demo 仓文件真被改  ← 换面(产物对账)
```

单面自证抓不到投影漂移 —— 那正是 OC 的头号病(同一份真相被抄第二遍,两份各自演化,
而没有任何东西会因此报错)。所以**写在哪个面,就绝不在那个面验**(铁律 7)。

## 断言

| 步骤 | oracle_kind | 验什么 |
|---|---|---|
| `P1_SEED` | deterministic | 经 `team_commit` 落卡(ADR-0009:Hermes 是看板控制结构的唯一写者,手不能自己摆卡) |
| `P1_UI_SEES` | deterministic | **MCP 写 → 浏览器读**:卡出现在屏幕上 |
| `P1_HAND_WORKS` | behavioral | codex 经 thin 面领卡、真改文件、发 `work_signal` |
| `P1_UI_REFLECTS` | deterministic | **手面写 → 浏览器读**:权威说什么,屏幕就得说什么 |
| `P1_ARTIFACT` | deterministic | 产物对账 —— 看板说 done ≠ 活真干了,真相在文件里 |
| `P1_CLEANUP` | deterministic | 撤残卡 + 删探针文件(测试不留痕) |

`P1_UI_REFLECTS` 刻意**不写死某个状态**:卡最终是 done 还是 blocked 取决于手怎么判,
那不归本步管;本步只管**两面是否一致**。

## 两个必须交代给盲测 actor 的语义(第一轮就栽在这)

1. **卡是被 bridge 代持(`leased`)的,不是"空闲待领"。** bridge 是那个「假 spawn、在等人」
   的占位,持着 `run_id` 心跳等手的终端信号(`e2e/DESIGN.md` §3.2)。第一轮简报没说,
   codex 老老实实报告「只有其他会话已租约中的卡」就收工 —— **手没错,是简报没说清**。
2. **`work_signal` 必须显式带 `board`。** 不带时 `P.resolve` 会去问客户端 roots,
   而脚本客户端不报 roots → 死等 = CC18 记过的 "signal hang" 真根因。

## 跑

```bash
./p1-card-lifecycle/journey.sh
./p1-card-lifecycle/journey.sh --only P1_ARTIFACT
```
