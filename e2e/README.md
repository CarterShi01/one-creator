# OC+CC 端到端测试 — 快速上手

one-creator(基于 Hermes 的 AI OS)的端到端 harness。从真实入口验证五个面:
pure-chat webui、kanban 看板、CC 协作开发、团队管理、团队 core profiles。

设计原理 / 机制 / 发现见 [`DESIGN.md`](./DESIGN.md)。本文只讲怎么用。

```
e2e/
├── run.sh              # 入口:dry | live | list | audit | record | report
├── README.md           # 本文
├── DESIGN.md           # 设计文档
├── CASES.md            # 用例目录(id ↔ tc_ 由 `run.sh audit` 强制对齐)
├── lib/
│   ├── common.sh       # 配置 + 断言器 + 用例注册(Zone-0,不花钱)
│   ├── cc-mock.sh      # claude -p 人机交互 mock,三重成本门
│   ├── mcp_call.py     # 极简 brain-mcp HTTP/JSON-RPC 客户端(免费)
│   └── webui.sh        # webui 存活探测
├── cases/*.sh          # 用例(CASE 声明 + tc_<ID> 函数)
└── report/             # 结果 jsonl + 渲染出的 markdown 报告
```

## 前置条件

- 在能连 tailnet 的机器上跑(brain-mcp 鉴权 = tailnet 成员资格,无 token)。
  默认端点 `100.80.85.62:8932`(orchestrator)/ `:8930`(thin);可经
  `OC_TS_IP` / `OC_E2E_EP_*` 覆盖。
- 线上栈在跑(webui、brain-mcp、dispatcher)。
- `python3`、`bash`、`curl`;`jq` 可选(断言器无 jq 也能降级跑)。
- 仅 live 模式额外需要:`LIVE_HOME`(默认
  `/home/claude-user/workspace/one-creator`)内有 `team/scripts/cc.sh`;
  `claude` 在 PATH 上;一个一次性 demo repo(默认
  `/home/claude-user/workspace/oc-e2e-demo`,无 remote)。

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

`run.sh live` 自动:**创建 `team/.cc-allow-headless` 开关文件**(不调 `cc.sh on`,
不动创始人的 dispatcher 凭证 lock 态;mock 用 claude-user 自己的 Max 凭证) → 设
`OC_E2E_ALLOW_CC=1` → 跑 suite → **无论 exit/INT/TERM 都 trap 删除开关文件复位 OFF**
(文件本就存在则保留)。你不需要手动开关。

## 记录 browser 用例

pure-chat 渲染、看板 UI、team 面板、DAG 这类 UI 用例,经 Windows 的 a-browser
对**公网** URL(`https://enjoyapier.cloud`,真实登录)人工操作,然后回写结果:

```bash
./run.sh record KB03 pass "看板 UI 卡显示 done,DAG 边正确"
./run.sh record PC02 fail "pure-chat threading 串了"
```

## 读报告

每次 `dry`/`live` 跑完会自动渲染报告;也可单独渲染:

```bash
./run.sh report                                   # 渲染最近一次结果
./run.sh report report/results-<RUN_ID>.jsonl     # 指定结果文件
```

报告写到 `report/report-<RUN_ID>.md`,含总计(pass/fail/skip)、按面汇总表、
逐用例明细。**有任意 fail 时退出码非零**(可挂 CI)。

## 安全保证(为什么默认安全)

- **三重成本门**:`claude -p` 只在 `OC_E2E_ALLOW_CC=1` **且** `LIVE_HOME` 有
  `team/.cc-allow-headless` **且** `E2E_MODE=live` 三条全成立时才会被调起;
  否则 `cc-mock.sh` 直接 `exit 3`,零花费、根本不调 `claude`。
- **总会恢复 OFF**:`run.sh live` 创建的开关文件包在 trap 里,任何退出路径都删除复位。
- **硬门够不到**:mock 在无 remote 的一次性 demo repo 里、以该 repo 为 cwd 运行,
  push / deploy / 花钱 / 改凭证等 7 类硬门在结构上够不到;真撞门时 mock 发
  `signal(blocked, ...)` 而非 done。
- **大脑零改动**:整套验证不改 brain / bridge / dispatcher 任何逻辑,只自动化
  「人把卡做完」这一步(详见 DESIGN.md §3)。
