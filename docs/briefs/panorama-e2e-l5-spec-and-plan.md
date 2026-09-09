# 全景端到端(L5)—— 规格与实施计划

> **一句话**:现有验证面把 OC 切成了三段各自为政的测试(真脑无浏览器 / 真浏览器无脑 /
> 真 actor 无浏览器),而真人是**在多个面之间穿插操作**的。本文补上那根穿插轴:
> 一个同时握着浏览器、两只手和 Zone-0 断言器的 driver,让「写在 A 面、验在 B 面」成为纪律。
>
> 上位章节 → [`docs/design/verification-plane.md`](../design/verification-plane.md)。
> 怎么跑 → [`e2e/README.md`](../../e2e/README.md) 与 `e2e/scenarios/README.md`。

## 1. 为什么需要它(三条实证,2026-08-04 实测)

| 现象 | 说明 |
|---|---|
| **F16 影子板仍在** | `recall_board` 此刻同时返回 `algorithm-practice` 与 `algorithm_practice`。2026-07-16 记的产品级缺口(`team_commit` 无 slug 校验 → 一个连字符 typo 静默开影子板、dispatcher 照常在上面派工烧 token),三周未修,且上一轮测试残留没清 |
| **cockpit 那道 CI 闸长期红** | `partner/ui-actions/breakpoints` 三个 spec 都在等 `c0761b6` 删掉的「展开 OC 助手」按钮,而 `ui-actions` 与 partner 都在 `cockpit-validate` 的步骤里。**长期红的套件等于没有套件** |
| **前端从没对真脑验过一次** | 主 config 走 `VITE_OC_OFFLINE=1` fixture;partner/member config 虽然 `OFFLINE=0`,打的却是 `mock-partner-brain.mjs`。`agent-relay.md` 自己也承认「panel→浏览器那一跳没有登录态证据(e2e 走 mock brain,证不了)」 |

三条指向同一个空洞:**L2(真脑无浏览器)与 L3(真浏览器无脑)之间有一条从未闭合的缝**,
而真人的日常操作整条走在这条缝上。

## 2. 分层轴:按**边界**分,不按代码分

标准金字塔(unit/integration/e2e)在 OC 上是错的抽象。OC 的使命是「在人与 agent 协作的
每一道边界上管理上下文」,那它的失效也长在边界上,不长在函数里。所以分层轴 = **被测的是哪道边界**:

| 层 | 被测边界 | 现状 |
|---|---|---|
| L0 | 声明 ↔ 生成物(repo 内两份真相) | ✅ 10 道 CI 闸,最硬 |
| L1 | 模块内行为 | ✅ 就地 selftest |
| L2 | 手 ↔ brain-mcp(服务面 / wire) | ✅ `e2e/cases` 107 条,**不在 CI** |
| L3 | brain ↔ 座舱 UI(投影面) | ⚠️ Playwright,**对的是 fixture / mock brain** |
| L4 | 人 ↔ 单个入口(旅程) | ⚠️ `scenarios` S0–S9 齐备,**基线陈旧** |
| **L5** | **人 ↔ 多入口穿插(全景)** | ❌ **本文要建的** |

L5 不替代任何一层。它**复用** L2 的断言库、L4 的 actor/wipe/judge/preflight、L3 的选择器,
只补那根穿插轴。`e2e/README.md` 结尾早已把问题写明:*「bash 调不了 a-browser……要把两者
自动穿插,得有一个同时握着 a-browser 和 shell 的 agent 级 driver」*—— L5 就是它。

## 3. 架构:四条臂 + 一个 driver

```
                    ┌──────────── driver(编排 + 单一时间线)────────────┐
                    │                                                  │
   臂① 浏览器           臂② 全权手            臂③ 远程不可信手      臂④ 裁判(oracle)
   Playwright           claude -p             codex exec           mcp_call.py
   → oc.enjoyapier      → :8932 座舱面        → :8930 thin 面      → :8932 + :8930
   (真登录态)          (创始人 / partner)    (远程手真契约)      (Zone-0,唯一权威)
                    │                                                  │
                    └──── 共享真值 = board / WorkItem / Context ────────┘
```

**关于臂③的保真度,诚实说明**:把本机 codex 接到 `:8930`,**这不是"模拟"远程手,
这就是远程手契约本身** —— `docs/partner-handbook.md` 写明「thin `:8930` 只给远程/不可信的手
(如 Windows 上的 Codex)」。被模拟掉的只有机器的物理位置,persona 边界、失明约束、
准入 token 全是真的。

**臂①的拓扑 = 混合**(创始人 2026-08-04 拍板):确定性步骤(登录 / 四动作 / 读摘要)
由 Playwright 脚本打真公网座舱并吐 JSON 给 oracle;可发现性与「像真人一样探索」留给 agent actor。
这样 L5 的绝大部分能进无人值守编排器,只有体验评分需要 agent。

## 4. 铁律

现有六条照搬(测试不碰主代码 · 黑盒入口 · 每场景先 wipe · 扮演≠自评 · 成本上限 · 三重成本门),
针对 L5 特有的失效**补三条**:

7. **跨面写读分离** —— 任何状态变更,**写在哪个面就绝不在那个面验**。在座舱点了放行 → 去
   `:8930` 与 `mcp_call` 验,三点成面。单面自证抓不到投影漂移,而投影漂移正是 OC 的头号病。
8. **oracle 分级** —— 每条断言声明 `oracle_kind ∈ {deterministic, behavioral, judgment}`。
   **只有 deterministic 的红能直接算产品缺陷**;behavioral 红先复核断言;judgment 只打分不判读。
   上一轮 10 个硬红最后归类是「产品真缺陷 0 个未修」——那是**分类没前置**烧掉的复核成本。
9. **每条「不得…」的设计不变量 = 一条待写的负例。** 验证面第②档「红绿例」目前只在 validator
   上执行了,**没在系统级不变量上执行**。已找到 5 条已写明、大概率零覆盖的:

   | 不变量 | 出处 |
   |---|---|
   | 隧道断掉时面板必须报错,**不得回落到上一份快照** | `design/cockpit-layout.md` |
   | 短 TTL 快照缓存**必须按 principal 分键** | 同上 |
   | Gateway 不可达时必须明说,**不得降级成本地假答** | `design/agent-relay.md` §0 |
   | `X-OC-Principal` **入口必剥** | `cockpit/gateway/src/proxy.ts::STRIP` |
   | **认不出身份 = 匿名,不是创始人** | `CLAUDE.md` §用户维度 |

## 5. 场景:P 系列(按 OC 的功能层切,不按模块切)

用 `P` 前缀与 `scenarios/sN`(L4 单面旅程)区分。顺序即实施与开跑顺序。

| # | 场景 | 打哪层功能 | 穿插的面 | 为什么排这里 |
|---|---|---|---|---|
| **P0** | 三面同真 | 投影层 | 浏览器 + :8932 + :8930 | 最便宜的冒烟:同一块板三方读一致 + thin 看到的确实更少。**先证 harness 自己通**,顺带直接抓投影漂移 |
| **P1** | 一张卡的完整生命周期 | 执行层 + 行动面 | 四臂全上 | 浏览器发 goal → 脑分解 → 浏览器看卡 → codex(thin) 领卡干活 → claude(:8932) 复核 → 浏览器放行/撤销。覆盖 ADR 0081 主链 + 座舱四动作闭集,**每一跳换面验** |
| **P2** | 用户维度串台猎杀 | 治理层 | 双 principal + 红队注头 | 刚落地、最没被测过、失败即事故。验「一个资源恰好一个 owner」「入口必剥」「缓存分键」 |
| **P3** | 两种分辨率 | 上下文编译层 | cockpit 摘要 vs `build_worker_context` | 同一个 WorkItem,人拿到的那份与 agent 拿到的那份,**各自能否独立完成决策**。judgment oracle 的正当用武之地 —— 直接测使命本身 |
| **P4** | 降级与负例 | 韧性层 | 断隧道 / 停脑 / 停 Gateway | 铁律 9 那 5 条的执行体。**故意弄坏,看它是不是老实说坏了** |

## 6. 整合:复用什么,新增什么

**零改动复用**:`e2e/lib/mcp_call.py`、`e2e/lib/common.sh` 断言器、
`e2e/scenarios/lib/{actor.sh,wipe.sh,journey-common.sh,preflight.sh}`(三重成本门与 trap 复位
原样继承)、`run-all.sh` 的编排 / judge / aggregate。

**新增四件**:

| 新增 | 干什么 |
|---|---|
| `e2e/scenarios/lib/codex-actor.sh` | 臂③:`codex exec` 钉 thin `:8930`,与 `actor.sh` 同款三重成本门 |
| `e2e/scenarios/lib/browser-probe.mjs` | 臂①:Playwright 打真公网座舱,登录 → 读 → 吐 JSON |
| `e2e/scenarios/pN-*/journey.sh` | P0–P4,与 `sN` 同构(README + journey.sh) |
| `preflight.sh` 的 `CAP_PUBLIC` | 探 `oc.enjoyapier.cloud` 活否,与既有四个 CAP 同款 |

**两处纪律**:
- 浏览器选择器**必须从 `cockpit/web/e2e` 共用**,不许现写第二套 —— 否则就是又抄了一遍真相,
  正好违反验证面第①档。
- 报告落 `e2e/report/panorama/`,不塞进 `mode-b/` —— `scenarios/README.md` 已经为
  「两处 mode-b 含义不同」警告过一次,别叠第三层歧义。

## 7. 状态

- ✅ **前置:cockpit 红闸已修**(2026-08-04)。详见 §8。
- ✅ **harness 与 P0–P4 已落地并跑出首份基线**(2026-08-05):**20 pass / 2 fail**。详见 §9。

| 场景 | 硬断言 | judge(正确/易用/预期) |
|---|---|---|
| p0 三面同真 | 5/1 | 4/3/4 |
| p1 一张卡的完整生命周期 | **6/0** | 5/3/4 |
| p2 用户维度串台猎杀 | **4/0** | 5/3/4 |
| p3 两种分辨率 | 2/1(judgment) | 3/3/2 |
| p4 降级与负例 | **3/0** | 5/3/4 |

**P1 是这一层的存在证明**:座舱面落卡 → 屏幕看见 → **codex 经 thin `:8930` 真领卡、真改文件、
真发 `work_signal`** → 卡 done → 屏幕反映一致 → 产物对账通过。四条臂、三次换面,一条时间线。

## 8. 修红闸时顺带查清的事(findings)

1. **坏断言之后的断言等于不存在。** `partner.spec.ts` 那条 fail-closed 用例里,
   「展开 OC 助手」那次点击**之后**还有 ~12 条安全断言(三条 `partner_read_only` 403、
   隐藏卡 404、跨板不泄漏……),它们自 2026-08-03 起**一次都没执行过**。
   TODO 里记的「2 过 2 败」低估了损失:败的那条不是少测一个按钮,是**整段安全断言静默失效**。
2. **`mock-partner-brain.mjs` 从未实现 MCP session 握手。** `panel/src/tunnel.ts::openMcpSession()`
   要求 initialize 响应头带 `mcp-session-id`,拿不到就抛 `TunnelUnreachable` → 所有 `callTool` 一律 503。
   这个洞被上面那条挡着,五个月没人看见。已补。
3. **`/api/bot/runs` 已随 ADR 0088 整体退役**,而 partner spec 还在测它 —— 等价入口是
   Agent 中继 `/api/agent/runs`,且 partner 在它上面**不是收窄而是整面 founder-only**。
   断言已升级,并**分开断 GET 与 POST**(通用 partner 闸只挡 POST,中继必须自带一道)。
4. **UI Action 的唯一现存入口是 ⌘P 命令面板。** `executeUiAction` 的调用方只剩
   `CommandPalette` 一个。23 条故事已整体重指到 ⌘P,零模型、确定性,反而比原来干净。
5. 🔴 **partner 能进「行动」频道,而它背后的 API 必然 403。**
   `actions/registry.ts::PARTNER_VIEWS` 不含 `act`,`executeUiAction` 会拒;
   但 `LeftRail` 的 EDGE 区**无条件渲染**「行动」,`Shell` 的 partner 重定向表也不含 `act`,
   `palette.ts` 的 partner 频道集 `[...EDGE, ...]` 同样把它摆了出来。
   **同一份真相(partner 能进哪些频道)活在四处,其中两处漂了,没有任何东西会因此报错。**
   安全上不破(服务端硬拒是主防线,「UI 藏不是边界」),产品上是死胡同。
   **待裁决:补 UI 收窄,还是改闭集。** 裁完再回来加断言(现在加会红,而红的原因是产品)。
6. 🔴 **两条 board-view 守卫在 pristine HEAD 上就红**,且不在 CI 里。
   失败时页面已变成**登录页**。已排除「`board` 参数在传递链上丢失」这一假设
   (`ProjectBoards` 的绑定是对的)。根因未定位,需要单独一单。
   它守的正是「四动作闭集从运行页够不到」这类回归 —— 守卫本身失守。
7. **`.oc-chat*` 约 80 行 CSS 是孤儿**(无组件引用),`c0761b6` 的清理欠账。
8. **`member.spec.ts` 缺登录同步点**,整套 4 条长期红且不在 CI。
   `partner.spec.ts` 里已为同一个坑留了注释,这份漏了。已补,4/4 绿。

## 9. 首份基线的发现(2026-08-05)

### 9.1 产品缺陷(deterministic,可直接算)

1. 🔴 **`/api/cockpit` 漏了 `TunnelUnreachable → 503` 映射。**
   `panel/src/server.ts` 里有 **10 处**把隧道不可达映射成 `503 brain_unreachable`
   (`/api/board/card`、`/api/cron/*`、`/api/notebook/read`、`/api/agent/*` 全都有),
   **唯独座舱主数据路由 `/api/cockpit`(server.ts:508-511)没有 try/catch**,
   断链时回 `500 internal`。
   核心不变量没破(P0_NO_STALE 与 P4_UI_SHOWS_ERROR 都证明它**没有**端出陈快照),
   但前端因此分不清「脑不可达」与「未知错误」。P4 抓到了它在 UI 上的可见后果:
   屏幕报的是「`internal` — brain unreachable」,而不是那句该有的「脑不可达」。
   **归属:dev · 修法:补上与其余十处同款的映射。**

2. 🔴 **partner 能进「行动」频道,而它背后的 API 必然 403**(详见 §8.5,待创始人裁决)。

### 9.2 judgment(按铁律 8:**不能直接算缺陷**,只作信号)

3. 🟡 **人侧与 agent 侧看的不是同一件事。** 独立 judge(腾讯 hy3,与被测的手不同厂)
   连续三轮给出同向判读:*人份聚焦「待裁决的阻塞卡 + 备份告警」,agent 份却是另一批
   租借/等待中的任务,且完全不提阻塞与告警。*`human_decidable` 拿 5 分(人那份确实一眼可决),
   `same_intent` 只有 2 分。
   这条**不是 bug**,是一个值得创始人自己看一眼的产品问题:按使命的说法,两份应当是
   **同一个意图的两种分辨率**;而实测它们更像**两个各自独立的取景**。
   要不要收敛、往哪边收敛,是产品判断不是工程判断。

### 9.3 测试侧(harness 自己的坑,已修,记下来免得重犯)

| 坑 | 症状 | 教训 |
|---|---|---|
| ESM 裸导入按**文件位置**找 `node_modules`,不看 cwd | `cd cockpit/web && node ../../e2e/...` 仍报 `Cannot find package 'playwright'` | 用 `createRequire(WEB_PKG)` 显式定位 |
| `domcontentloaded` 后立刻 `count()` | React 没挂 → 判成"没有登录框" → 干等导航超时,报的却是"找不到导航"(离真因最远) | 先 `race` 等登录框**或**导航出现,再决定走哪条 |
| 归属字段名是 `created_by_ref` 不是 `owner` | 22 个 WorkItem 全判成"归属缺失",**假红且指向产品** | 铁律 8 的用处就在这:先分类再定性,否则拿测试缺陷冤枉产品 |
| codex 的 `approval_policy = "never"` **管不住 MCP 工具调用** | 工具全返回 `user cancelled MCP tool call`,手看起来跑完了却一个工具没调成 | 非交互必须 `--dangerously-bypass-approvals-and-sandbox`;保护靠结构(无 remote 的一次性仓)不靠审批门 |
| codex 事件形状是 `{"type":"item.completed","item":{"type":"mcp_tool_call"}}` | 只看顶层 type → `tools` 恒空,把"活没干"与"没记上"混成同一种红 | 判据必须落在 `item.type` |
| 简报没交代 `leased` 语义 | codex 诚实报告「只有其他会话已租约中的卡」就收工 —— **手没错,是简报没说清** | bridge 代持属于当时设计；当前边界见 `docs/design/80-verification/e2e.md` |
| panel 快照缓存 TTL = 60s | 掐断后 2s 就重载,拿到的是合法缓存却被判成"UI 吞掉故障" | **假红**。要测的是 TTL **之外**那一档 |
| `rec()` 用 `encoding="utf-8"` 写证据 | 页面文字里的孤立代理项让整条 rec 炸掉,那一步**从报告里消失** | 比断言红危险:红看得见,消失看不见。已改 `surrogatepass` |
| 可插值 heredoc `<<PY` 里写反引号 | 注释里的 `` `owner` `` 被当命令执行 | 该用 `<<'PY'`,或注释里不写反引号 |

> **这张表本身就是 §4 铁律 8 的证据**:首轮 7 条红里,**只有 1 条是真产品缺陷**,
> 其余 6 条是测试侧或分类问题。没有前置分类,这一轮会烧掉大量复核时间去追不存在的 bug
> —— 上一轮 Mode B 的「10 个硬红最后归类为产品真缺陷 0 个未修」是同一回事。
