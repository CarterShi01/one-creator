# Journey J01 — 修 bug 全旅程(跨界穿插,模拟一个真人)

> **这不是 per-surface 单点用例,而是一条时间线**:webui 座舱 ↔ CC ↔ webui,三面穿插,
> 以 kanban board / brain 为共享真值。回答"webui 和 CC 不该分开测,要穿插"的设计。

## 谁来驱动(driver)
**agent 级 driver**(座舱 CC,即一个同时握着 a-browser MCP + shell 的交互式 agent),
**不是** `run.sh`(bash 调不了 a-browser)。`run.sh` 负责其中的 CC 段(`cc_mock`)与
brain-mcp 断言;webui 段由 driver 用 a-browser 真点;每步结果用 `run.sh record` 回填。

前置:`E2E_MODE=live`(本旅程含 `claude -p`,计量);demo 仓 = `workspace/oc-e2e-demo`
(已埋 `mul` bug);webui 公网已登录;brain-mcp orchestrator 在线。

---

## 时间线(一个人的真实操作路径)

| # | 面 | 动作(driver 怎么做) | 期望 / 断言 | 回填 |
|---|---|---|---|---|
| 1 | **webui 座舱** | a-browser:切到 oc-e2e-demo workspace/board → 在 brain 模式 composer 发 goal:「修复 oc-e2e-demo 里 calc.py 的 mul bug,让 pytest 全绿」 | brain(cto)decompose 出 ≥1 张卡(assignee 落到 dev) | `record J01-1` |
| 2 | **board(MCP断言)** | `kanban_list board=oc-e2e-demo` 轮询 | 出现新卡;状态 todo→ready→running(被 bridge holder 认领) | `record J01-2` |
| 3 | **webui 看板** | a-browser:Kanban 面看该卡进 Running 列;(可选)确认收到飞书「有卡来了」 | 看板实时反映 running;飞书到达 | `record J01-3` |
| 4 | **CC(claude -p mock)** | `E2E_MODE=live e2e/run.sh live --only CC07`(或直接 `cc_mock`):awaiting_hand→kanban_get→改 `mul`→`signal done(run_id)` | mock `ok=true`、`expect_met=true`(用了 awaiting_hand);demo `git diff` 显示 mul 修正 | 自动(run.sh) |
| 5 | **bridge(MCP断言)** | bridge holder 下一 tick 收 signal | 卡 status→done;`current_run_id` 清空;无残留 running | `record J01-5` |
| 6 | **webui 看板/DAG** | a-browser:看板该卡进 Done 列;Dependency graph 节点状态更新;下游卡(若有)promote | done 渲染正确;DAG 着色更新 | `record J01-6` |
| 7 | **webui 审门(可选)** | 若 decompose 出了下游"上线/对外"类 gate 卡 → 它应停在 Blocked 等创始人;a-browser 在看板审批队列点 Unblock/Deny | gate 卡驻留 blocked,人工放行后才动 | `record J01-7` |
| 8 | **回归断言** | `cd demo && pytest -q` | 全绿(bug 真被修) | 自动 |

---

## 为什么这样才"真"
- **共享真值**:webui、CC、brain-mcp 读写的是**同一块 kanban board**——所以第 1 步在 webui 发的
  goal,第 4 步 CC 在 awaiting_hand 里就能拿到;第 5 步 CC 一 signal,第 6 步 webui 立刻反映 done。
  穿插天然成立,无需任何胶水状态。
- **覆盖了单点用例覆盖不到的接缝**:goal→decompose 的路由质量、dispatcher 的 promote+spawn 时序、
  飞书通知到达、bridge 握手、webui 实时刷新、下游门驻留——这些**面与面之间的交接**只有穿插旅程能测。

## 现状与待办
- 第 4 步(CC mock)+ 第 2/5/8 步(MCP/pytest 断言)**已可自动**(`run.sh live` + `cc_mock`)。
- 第 1/3/6/7 步(webui)目前 **operator/座舱 CC 用 a-browser 驱动 + `record` 回填**;
  要全自动需 agent 级 driver(见 README「跨界真人旅程」一节的机制约束)。
- 首轮我已分面验证过各步可行(CP10 跑通 CC 段;a-browser 跑通 webui 登录/看板/Team);
  **完整穿插一条龙(尤其第 1 步 goal→decompose 播种 + 第 5 步 bridge 握手)尚未端到端连跑**——
  这是把本 journey 从"分面已验证"提升到"一条龙实测"的下一步。
