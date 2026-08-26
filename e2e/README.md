# OC+CC 端到端测试 — 快速上手

one-creator(基于 Hermes 的 AI OS)的端到端 harness。从真实入口验证五个面:
pure-chat webui、kanban 看板、CC 协作开发、团队管理、团队 core profiles。

设计原理 / 机制 / 发现见 [`DESIGN.md`](./DESIGN.md)。本文只讲怎么用。

> 🧭 e2e 在整个验证体系里的位置(CI 闸 · 生成物 in-sync · selftest · 验收器 · 发布闸)见
> [`docs/design/80-verification/verification.md`](../docs/design/80-verification/verification.md)。
<!-- design-ref: verification -->

```
e2e/
├── run.sh              # 入口:dry | live | list | audit | record | report
├── README.md           # 本文
├── DESIGN.md           # 设计文档
├── CASES.md            # 用例目录(id ↔ tc_ 由 `run.sh audit` 强制对齐)
├── lib/
│   ├── common.sh       # 配置 + 断言器 + 用例注册(Zone-0,不花钱)
│   ├── cc-mock.sh      # claude -p 人机交互 mock,三重成本门
│   ├── mcp_call.py     # 极简 OC App 网关 HTTP/JSON-RPC 客户端(免费,带 Bearer)
│   └── webui.sh        # webui 存活探测
├── capability/         # 能力探针:sweep(能力面+漂移基线) / boundary(边界不变量)
├── cases/*.sh          # 用例(CASE 声明 + tc_<ID> 函数)
└── report/             # 结果 jsonl + 渲染出的 markdown 报告
```

## 前置条件

- **鉴权 = principal-scoped Bearer**:facade fails closed,需 `OC_APP_TOKEN`(或
  `OC_E2E_TOKEN`);`run.sh` 会从 `.env` 的 `OC_COCKPIT_TOKEN`(founder)自动解析,
  边界的 scope 探针另用 `OC_RUNNER_TOKEN`。默认端点 `100.80.85.62:8932/mcp`(部署态),
  或 `run.sh master-up` 起本地 master 实例(代码态);可经 `OC_TS_IP` / `OC_E2E_EP_*` 覆盖。
- 目标栈在跑(oc-app 网关、webui)。
- `python3`、`bash`、`curl`;`jq` 可选(断言器无 jq 也能降级跑)。
- 仅 live 模式额外需要:`claude` 在 PATH 上和一个可复制的 demo repo。runner 会
  创建无 remote 的一次性 clone，不在原 demo 上执行模型。

## dry 跑(默认,免费)

```bash
./run.sh dry                      # 跑所有 auto 用例;live 用例 skip,browser 用例 skip
./run.sh dry --surface kanban     # 只跑某个面
./run.sh dry --only KB01,KB02     # 只跑指定 id
./run.sh dry --tag auto           # 按 tag 过滤
./run.sh list                     # 列出已注册用例
./run.sh audit                    # 校验 CASES.md ↔ tc_ 函数对齐(漂移即 fail)
```

dry 全程不调计量模型:走真线的 MCP 调用是 Zone-0(免费),team 层 CLI 最多用
便宜的 brain-①(LKEAP),`claude -p` 在 dry 下被门拦死。

## live 跑(会花钱 —— 看清楚再跑)

```bash
./run.sh live                     # 额外跑 live 用例(用 claude -p mock)
./run.sh live --only CC01         # 建议:只跑你要的那一两个 live 用例
```

> ⚠️ **成本警告**:自 2026-06-15 起 `claude -p` 按 API 费率计入**计量的
> Agent-SDK 额度池**(订阅不再覆盖)。`live` 会真花钱。默认用 sonnet
> (`E2E_CC_MODEL=claude-sonnet-4-6`)省钱;请用 `--only` 限定范围。

真实 LLM journey 默认最多 30 个工具往返，并带每条调用 `$2.00` 的 provider budget
硬闸（可用 `OC_E2E_LLM_MAX_TURNS` / `OC_E2E_LLM_MAX_BUDGET_USD` 覆盖）。

`run.sh live` 自动在本轮临时根中创建成本门，设置 `OC_E2E_ALLOW_CC=1`，并在
exit/INT/TERM 时精确删除临时根。它不再写 live repo 的 `team/.cc-allow-headless`。

## 记录 browser 用例

pure-chat 渲染、看板 UI、team 面板、DAG 这类 UI 用例,经 Windows 的 a-browser
对 **tailnet 私域** webui(`$WEBUI_PUBLIC` = `…ts.net:9443`,真实登录;公网入口已下线)人工操作,然后回写结果:

```bash
./run.sh record KB03 pass "看板 UI 卡显示 done,DAG 边正确"
./run.sh record PC02 fail "pure-chat threading 串了"
```

## 读报告

每次 `dry`/`live` 跑完会自动渲染报告;live actor 的每一步还会旁路写出
`steps/<label>.receipt.json`。这是 provider-aware 的机器收据（usage、cache、turn、latency
和 provenance），不把 token 或成本塞进给人看的 condensed transcript；subscription/unknown
accounting 只报告 usage，不伪造现金成本。

也可单独渲染:

```bash
./run.sh report                                   # 渲染最近一次结果
./run.sh report report/results-<RUN_ID>.jsonl     # 指定结果文件
```

报告写到 `report/report-<RUN_ID>.md`,含总计(pass/fail/skip)、按面汇总表、
逐用例明细。**有任意 fail 时退出码非零**(可挂 CI)。

## 安全保证(为什么默认安全)

- **三重成本门**:`claude -p` 只在 `OC_E2E_ALLOW_CC=1`、本轮隔离成本门文件存在、
  `E2E_MODE=live` 三条全成立时才会被调起;
  否则 `cc-mock.sh` 直接 `exit 3`,零花费、根本不调 `claude`。
- **总会恢复 OFF**:成本门与全部写入 fixture 同属临时根，trap 精确删除。
- **高危动作够不到**:mock 在无 remote 的一次性 demo repo 里、以该 repo 为 cwd 运行,
  push / deploy / 花钱 / 改凭证在**结构上**够不到(2026-07-28 拆掉 7 类硬门后,
  这条**结构性隔离**就是剩下的那半边保护 —— 它从来不靠审批门);
  真干不下去时 mock 发 `signal(blocked, ...)` 而非 done。
- **大脑零改动**:整套验证不改 Brain 逻辑,只自动化
  「人把卡做完」这一步(详见 DESIGN.md §3)。

## claude -p mock 覆盖能力(诚实边界)

`claude -p` mock 替换的是「手动 CC」链里**人那一格**。手动 CC 的完整链:

```
进入 CC/Codex → brain-mcp
       → work_next 原子挑卡并签发 lease/run_id → work_context → 干活(Read/Edit/Bash/测试)
            ├─ CC 弹 permission,人逐个 allow/deny
            ├─ CC 问"对吗/选哪个",人多轮纠偏
            └─ 撞 7 硬门,人判断让它停
       → work_signal(done, run_id, result, summary)
            → Brain 校验 lease 并即时写终态 → 下游卡解锁
```

mock = `cd <demo仓>; OC_SESSION=1 OC_MCP_PERSONA=orchestrator claude -p "<brief>"
--output-format stream-json --permission-mode bypassPermissions --max-turns N`,
brief 里把"人的意图"写死；租约由本次 `work_next` 当场签发。

| 手动 CC 行为 | mock 覆盖 | 说明 |
|---|---|---|
| 挑活 `work_next` + `work_context` | ✅ 完全 | 真线真调(CP10 实测) |
| 真实干活:读写文件、跑命令、跑测试 | ✅ 完全 | CP10:改 mul bug→pytest 绿 |
| 完成/阻塞 `work_signal(done|blocked)` | ✅ 完全 | run-id/lease 守卫照常 |
| 跨界上报 `report kind=discovery` | ✅ 完全 | 内外环契约手侧动作 |
| 按角色起 @role subagent | ✅ 可covered | brief 指定即可 |
| 风险审批门自我克制 | — 不适用 | 7 硬门已于 2026-07-28 整体拆除,无此行为可测 |
| 逐条 permission 人工审批 | ❌ 不覆盖 | 现用 `bypassPermissions`=全自动放行 |
| 多轮人机对话/中途纠偏 | ❌ 基本不覆盖 | `claude -p` 单发,人的临场判断只能预写进 brief |
| 人的品味/上下文/战略改向 | ❌ 不覆盖 | 真人独有,只能近似 |
| 模型档一致性 | 🟡 | 默认 sonnet 省钱,可 `E2E_CC_MODEL` 切 Opus |

**结论**:忠实 mock「手动 CC 的**自主执行**段」(收卡→干→完成/阻塞的端到端闭环),
足以做**流水线回归**;mock 不了「**人**的交互/判断」段(多轮对话、逐条审批、临场改向、
品味)——这些被 brief 预设近似替代,是近似非等价。**做管道回归够用且真实;做手动 CC 的
人机 UX 测试它不是替身。**

往"人"那边再推的可选档(暂未启用):① `claude -p --input-format stream-json` /
`--resume <session>` 脚本化多轮对话;② `--permission-mode default --permission-prompt-tool`
按规则 mock 逐条 allow/deny;③ brief 指定角色 + Opus 档。

## 跨界真人旅程(journey)—— 不要把 webui 和 CC 分开测

> 真人不是"在 CLI 里干一段、再单独点 webui",而是**在多个面之间穿插操作**:webui 座舱
> 发起/审批/看板 → 切进 CC 干活 → 回 webui 看 DAG/审下游门……所以**最真实的模拟是把
> a-browser(webui)步骤与 claude -p(CC)步骤编织进同一条时间线**,而不是各测各的。

per-surface 的单点用例(PC*/KB*/TM* 等)是**功能级覆盖**,保留;但要测"一个人的真实操作
路径",需要 **journey(跨界旅程)** 用例,见 `e2e/scenarios/`。

**为什么现在 per-surface 是分开的(机制约束,诚实说明)**:`run.sh`(bash)能起
`claude -p`,但**调不了 a-browser**——a-browser 是 MCP 工具,只有**交互式 agent**(座舱 CC /
我)能调。所以浏览器用例目前是"operator 驱动 + `run.sh record` 回填"。要把两者**自动穿插**,
得有一个**同时握着 a-browser 和 shell 的 agent 级 driver**(座舱 CC 本身),bash 单独做不到。
三个面共享**同一后端真值**(kanban board / brain),所以穿插天然成立——只是 driver 不是 bash。

**journey 示例(`scenarios/journey-fix-bug.md`)**:① (webui)座舱发 goal「修复 oc-e2e-demo
的 mul bug」→ brain decompose;② (webui 看板)看 card ready;③ (CC claude -p mock)
`work_next`→改→`work_signal done`;④ (webui)看板 done、DAG 更新、
审下游门。**一条时间线、三面穿插、board 当共享真值**——这才是一个真人的操作旅程。
