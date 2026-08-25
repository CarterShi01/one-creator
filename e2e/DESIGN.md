# OC+CC 端到端测试 harness — 设计文档

本文档讲清楚 `e2e/` 这套 harness 的设计意图、核心机制与取舍。
快速上手见 [`README.md`](./README.md);本文是工程设计参考。

代码注释保持英文,本文用中文。

---

## 1. 目标

为 one-creator(基于 Hermes 的「AI OS」)做**端到端**验证 —— 从真实用户入口
打进去,沿真实链路跑通,而不是单测某个函数。被测的五个面:

1. **pure-chat webui** —— 对话面渲染 / threading。
2. **kanban 看板** —— 卡的创建 / 流转 / 完成,看板 UI 与 DAG。
3. **CC 协作开发** —— 大脑派卡 → Claude Code 手干活 → 回写完成的闭环。
4. **团队管理** —— roster / 路由 / checkup 等 team 层 CLI。
5. **团队 core profiles** —— 角色 profile 的生成与一致性。

三条设计铁律:

- **走真线(same wire)**:ACT 与 ASSERT 都走真实 hand 用的同一根线
  —— OC App 的单一 Contexture 网关(Streamable-HTTP/JSON-RPC,`:8932/mcp`)。
  wire 只暴露 4 个网关动词(`contexture_discover/open/invoke/invoke_read_only`);
  业务操作是斜杠 ref(如 `workitem/list-workitems`),经网关调用。不在进程内
  `import` oc_app,也不私开后门。
- **大脑逻辑零改动**:验证 CC 闭环不需要改 Brain 的执行逻辑。
  整个自动化只替人按下「人在 Claude Code 前把卡做完」这一步(见 §3)。
- **默认不花钱**:除了被显式打开的 `claude -p` mock,所有动作都是 Zone-0
  数据操作(不调模型),因此 `dry` 跑全程免费(见 §4)。

harness 活在 repo 里(`one-creator-work` worktree),通过 HTTP 跟**线上活栈**
说话,所以它能从任意 worktree 跑,不依赖自己所在目录是不是部署目录。

---

## 2. 被测系统与端点

| 组件 | 端点 | 角色 / 权限 | 说明 |
|---|---|---|---|
| oc-app 网关(founder)| `http://100.80.85.62:8932/mcp` | founder principal(`OC_COCKPIT_TOKEN`);**ADR 0091 隔离在数据侧** | 默认 `EP_ORCH` |
| oc-app 网关(runner)| `http://100.80.85.62:8932/mcp` | runner principal(`OC_RUNNER_TOKEN`,project-scoped);与 founder **同一端点**,靠 token 区分 | 默认 `EP_THIN`;旧 :8930 别名已随 brain-mcp 退役 |
| oc-app 本地实例 | `http://127.0.0.1:8932/mcp` | master 代码态黑盒基准 | `run.sh master-up` 起(见 §4);活端点=部署态 |
| webui 私域(tailnet) | `https://vm-0-13-ubuntu.tailc5ed2d.ts.net:9443`(=`$WEBUI_PUBLIC`) | 密码门(`HERMES_WEBUI_PASSWORD`) | UI 用例真实入口 |

- **鉴权 = principal-scoped Bearer**:facade fails closed(`EnvironmentTokenVerifier`),
  每个请求带 `Authorization: Bearer $OC_APP_TOKEN`。`run.sh` 从 `.env` 的
  `OC_COCKPIT_TOKEN`(founder)/`OC_RUNNER_TOKEN`(runner)解析。请求/响应是 SSE
  (`text/event-stream`),`mcp_call.py` 负责解析。
- IP / 端点全部可经环境变量覆盖(见 `lib/common.sh` 顶部:`OC_TS_IP`、
  `OC_E2E_EP_ORCH`、`OC_E2E_EP_THIN`、`OC_E2E_WEBUI_*`)。
- **线上部署目录** = `/home/claude-user/workspace/one-creator`。harness 只读它的运行
  配置；所有会写的 HOME、Team 源和 demo 都复制进本轮临时根。

---

## 3. 核心:`claude -p` 人机交互 MOCK(创始人订正模型)

### 3.1 它在替谁按按钮

正常的 OC+CC 回路里,流程到了「外部手(claude-code)卡」时,需要一个**人**:
坐在 Claude Code 前跑 `/work`,把卡做完。
**我们只自动化这最后一步「人把卡做完」**,用 headless 的 `claude -p` 顶上。

关键:**这不需要改大脑执行逻辑。** 机制完全骑在现有公开 MCP 行为上。

### 3.2 机制(逐步)

mock = 一个 `claude -p`,扮演「把等待中的卡做完」的人，走四步公开协议:

1. `work_next(project)` 原子筛选、claim 并签发 `lease/run_id`；
2. `work_context(task_id, board)` 读取卡与上游交接；
3. 在无 remote 的 demo clone 里真干活；
4. `work_signal(task_id, run_id, sig='done', result, summary, board)`。

Brain 在同一次 `work_signal` 中校验 lease、写终态并解锁 DAG，不依赖常驻 holder 或
周期 tick。做不下去时发 `work_signal(sig='blocked', question/options)`，形成统一
`work_pending`；人通过 `work_respond` 回答后，新执行轮次重新 `work_next`。

### 3.3 时序图

```
founder           webui/Team             Brain MCP                         CC/Codex mock
  │                   │                      │                                  │
  │ goal/confirm ────►│── team_commit ─────►│ 建 WorkItem + cards              │
  │                   │                      │◄──── work_next(project) ─────────┤
  │                   │                      │ claim + lease(run_id) ──────────►│
  │                   │                      │◄──── work_context ───────────────┤
  │                   │                      │                                  │ 在 sandbox 干活
  │                   │                      │◄──── work_signal(done,run_id) ───┤
  │                   │                      │ verify lease + terminal + unlock │
  │                   │◄── snapshot done ───│                                  │
```

需要人判断时:mock 发结构化 `work_signal(blocked, question/options)`；回答经
`work_pending/work_respond` 共用真相完成，不绑定通知渠道。

### 3.4 为什么是「投种 = 真实路径」,不是 plan_commit

播卡走**真实路径**:创始人把一个 GOAL 发进看板 chat(我们用 a-browser 在 webui 里发),
Hermes(cto)把它分解成卡。**自动派发开着时我们不用 `plan_commit` 播卡**
—— 原因见 §7 的真实行为发现 1/2/3。

### 3.5 为什么是 `claude -p` 而不是订阅

自 2026-06-15 起,`claude -p`(print/headless)按 **API 费率计入计量的
Agent-SDK 额度池**;交互式订阅不再覆盖程序化调用。所以它**默认必须关**,
只在跑测试 batch 时打开 —— 创始人接受测试运行的计量成本。

---

## 4. 三重成本门(`lib/cc-mock.sh`)—— 「只在测试时开,其余永远关」

`cc-mock.sh` 在以下三条**全部成立**之前一律**拒绝**(`exit 3`,零花费,根本不调
`claude`):

1. **`OC_E2E_ALLOW_CC=1`** —— 只由 `run.sh live` 模式设置,且包在一个无论
   exit/INT/TERM 都会恢复 OFF 的 trap 里。
2. **`OC_E2E_HEADLESS_GATE` 指向的本轮临时门存在** —— 不复用 live repo 开关。
3. **`E2E_MODE=live`** —— dry 模式永远不可能调起 `claude -p`。

`run.sh live` 创建本轮临时根和成本门，克隆并移除 demo remote，设置
`OC_E2E_ALLOW_CC=1`，最后由 trap 精确删除临时根。它不写 live Team、真实 HOME 或 demo。

纵深防御:`common.sh` 的 `cc_mock()` 默认把 `OC_E2E_ALLOW_CC` 兜底为 `0`;
真正翻开它的只有 `run.sh live`。

省钱与安全的额外设定:

- mock 默认模型 `claude-sonnet-4-6`(`E2E_CC_MODEL`)—— 它只证明管道通,不需要
  顶配,用 sonnet 省钱(需保真时覆盖)。
- mock 以 **cwd = demo repo** 运行,项目自动解析到 `oc-e2e-demo`;且因为是个
  **无 remote 的一次性 repo**,硬门动作(push / deploy / 花钱 / 改凭证)在结构上
  **够不到**。

---

## 5. harness 分层

| 层 | 工具 | 计费 | 说明 |
|---|---|---|---|
| ACT + ASSERT 走真线 | `lib/mcp_call.py`(经 `common.sh` 的 `mcp_orch`/`mcp_thin`) | **免费(Zone-0)** | 极简 Streamable-HTTP/JSON-RPC MCP 客户端:initialize 握手 → `mcp-session-id` → `tools/call`,解析 SSE。从不调模型。 |
| 确定性状态断言 | brain-mcp 工具(`recall_board`/`work_context`/`team_roster` 等) | 免费 | 读看板/roster 状态,与 UI 渲染的是同一份数据。 |
| webui UI 用例 | a-browser 对**公网** URL,operator 驱动 | 免费 | pure-chat 渲染、看板 UI、team 面板、DAG;用 `run.sh record <id> pass\|fail "<note>"` 回写。 |
| 团队/Profile CLI 用例 | `distribution/profiles/ops/compile.py`、`team/governance/recommend/equip.py`、`team/governance/checkup.py`、`team/governance/routing/{gate.py,score_native.py}` | **可在 dry 跑** | 这些**可能**调便宜的 brain-①(LKEAP,经 `cli-proxy-api:8317`),**不是**计量的 Anthropic 池,所以 dry 模式允许。 |

**唯一被门控/计量的路径只有 `claude -p`。** 其余皆免费或走便宜的 brain-①。

### 用例注册与 tag

每个 `cases/*.sh` 文件用以下两件声明一个用例:

```bash
CASE <ID> <surface> <tags> "<one-line description>"
tc_<ID>() { ...assertions...; case_pass|case_fail|case_skip "..."; }
```

tag(逗号分隔):

- `auto` —— bash 可跑,dry + live 都跑。
- `live` —— 需要 `claude -p` mock,**仅 live**;dry 模式自动 skip。
- `browser` —— a-browser operator 驱动,经 `run.sh record` 回写;不自动跑。

ID 命名前缀对应五个面:`PC`(pure-chat)、`KB`(kanban)、`CC`(CC 协作)、
`TM`(team 管理)、`CP`(core profiles),后接两位数字,如 `KB01`。

### `run.sh` 子命令与过滤器

- 子命令:`dry` | `live` | `list` | `audit` | `record` | `report`。
- 过滤器:`--surface <name>` | `--only <ID[,ID...]>` | `--tag <tag>`。
- **`run.sh audit`** 强制一条一致性不变式:**每个 `CASES.md` 里的 id ↔ 一个可跑的
  `tc_` 函数**;漂移即 fail。这就是创始人看重的 as-code 纪律 —— 目录(声明)与
  harness(现实)必须对齐,不对齐就编译失败。

---

## 6. 如何扩展(加一个用例)

1. 选/建一个 `cases/<surface>.sh` 文件(`run.sh` 会 source `cases/*.sh`)。
2. 在文件里加两行:`CASE <ID> <surface> <tags> "<desc>"` + 对应的 `tc_<ID>` 函数。
3. `tc_<ID>` 里只用 `common.sh` 的断言器(`assert_eq`/`assert_contains`/
   `assert_nonempty`/`assert_json_ok`),失败时 `CASE_ERR` 会带原因;结尾**必须**
   恰好调一次 `case_pass` / `case_fail` / `case_skip`。
4. ACT/ASSERT 用 `mcp_orch <tool> '<json>'` 或 `mcp_thin ...`(走真线、免费)。
   需要 `claude -p` 的用例打 `live` tag,内部调 `cc_mock --label <ID> --brief ...`。
5. 在 `CASES.md` 登记同一个 ID(否则 `run.sh audit` 会红)。
6. 跑 `run.sh audit` 确认目录 ↔ harness 对齐,再 `run.sh dry` 验证。

约定:`live` 用例在 dry 下应能优雅 skip(`run.sh` 已替你做);`browser` 用例
不写自动断言,只在 `CASES.md` 描述操作步骤,人工 `record`。

---

## 7. 已发现的真实行为 / 设计取舍

以下是对线上活栈的实测发现,直接塑造了上面的设计:

1. **活栈自动派发是开着的**(`dispatch_in_gateway=true)。
   好处:与生产一致。后果:**手不能自己摆卡**;建卡是大脑的活(从一个 goal
   decompose 出来)—— 这正确地强制了 ADR-0009「Hermes 是看板控制结构的唯一写者」。
   所以 §3.4 的播卡走「发 GOAL → cto 分解」的真实路径。

2. **`plan_commit` 直接落卡**(2026-06-15 起):HITL 治理门 + dispatcher "prepare-only"
   硬门 + `allow_live_dispatcher` 参数**已整体移除**(1.0 未跑通前过早,见
   docs/design/3-control/brain-mcp.md)。落卡后 hand 通过 `work_next` 原子提升并领取；
   真闸=执行时人在 CC + CC permission。
   → 原 KB04(测拒绝)/KB05(测 allow_live_dispatcher 透传)已退役,合并为新 KB04(测直接落卡)。
