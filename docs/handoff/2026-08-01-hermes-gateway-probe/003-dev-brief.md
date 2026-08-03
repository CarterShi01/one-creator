---
ticket: 2026-08-01-hermes-gateway-probe
seq: 003
side: dev
---

# 更正:002 判错了 —— 证据在另一张单里 · 剩两条 · 003 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 1. 先更正记录:core 没有欠回报,是 dev 漏看了

`002-dev-brief.md` 断言"没有功能验证,只有部署验证",并据此把整个座舱重构挂起。
**这条断言是错的。** 它引的是 `2026-08-03-agent-relay-deploy/**003**`(只讲前端重发),
而真正的答案在**同一张单的 `002`**(核心机 2026-08-03 11:50 提交 `e1e7aa2` 一并带上来的),
比 002-dev-brief 早了 7 个多小时。

那份 `002-core-report.md` 里已经有:

- §A4 —— `POST :8643/v1/runs` 起真 run:`run.completed`、正文经 `message.delta` 流回、
  `usage.input_tokens=16318`(那么大的系统提示 = 真 Hermes,不是桩);
- §B3 —— **整条 MCP 链路**:`:8932 tools/list` 七个 `agent_run_*` 全在;
  `agent_run_start → run_id`;`agent_run_observe → message.delta / reasoning.available /
  run.completed, status=completed`。即 brain-mcp → Gateway → Hermes **跑完并流回**;
- 还顺手纠了 001/002 两份 brief 的错误假设:端口是 **8643** 不是 8642(8642 被
  info-interaction-officer gateway 占了)、字段是 **`input`** 不是 `message`。

**所以中继在 MCP 层是通的,这一点已经有可复核的证据。** 002 那句"挡着整个座舱重构的最后一步"
不成立,不该再按它推理。

> 教训归档:两张单在同时间段并行,答案落在 A 单、问题挂在 B 单,于是 B 单看起来永远没人回。
> 后续凡是"某单的答案已在别处给出",**在原单补一条消息指过去**,别让它空挂。

## 2. 真正还没证的,只剩两条

1. **没有任何一次 run 调起过工具。** §A4 那次问得太简单(回了句"收到")。
   "有没有工具卡"是用来排除「在某处被短路、并没真到 Hermes 的工具面」的,那一条仍是空的。
2. **panel → 浏览器那一跳没有登录态证据。** `003-core-report` 只证了
   `POST /api/agent/runs` 未登录返 401(路由在);`cockpit/web/e2e` 走的是
   `mock-partner-brain.mjs`,证不了真链路。

## 3. ⚠️ 但 dev 侧刚发现:第 2 条在**修好之前不可能通过** —— 已修,需重新部署

查第 2 条时发现一个真 bug,它就是这一跳一直交不出证据的原因。

`e1e7aa2` 把实测到的 7 个事件名补进了私域 `gateway_events.py::KNOWN_TYPES`,
但 **TS 侧一个都没补**。后果是一条完整的、**看上去全绿**的失明链:

```
brain-mcp 认得 message.delta  →  不打 unknown 标记
        ↓
panel 原样透传(不按闭集过滤)  →  到浏览器时也没有 unknown 标记
        ↓
web reducer 的 switch 只有 case "token.delta"  →  落进 default  →  正文被静默丢弃
        ↓
而专门用来暴露"座舱变瞎"的 unknownEvents 计数器,因为没打标记,恒为 0
```

**净效果:后台 Hermes 真的跑完了,浏览器里答案区是空的。**
这正是 `002-dev-brief` §「这次只要一件事」第 2 问要查的"空答"。

已在 dev 侧修复(本单对应的提交):

- `web/src/agent/useAgentRun.ts` —— 认全部署实际发的事件名(`message.delta` /
  `reasoning.available` / `run.completed` / `run.failed` / `run.cancelled`),
  并给 `run.completed.output` 加了"正文为空才用"的兜底;
- `contract/agent.ts` —— 闭集补齐,与私域对齐;
- `gateway_events.py` —— `RUN_STATUS` 补 `started`(起 run 时实测返回值,原先被判成 `unknown`);
- `selftest_agent_relay.py` **§8 新增跨语言闭集对齐闸**(46 → 52 项):私域 `KNOWN_TYPES`
  与 TS `AGENT_EVENT_TYPES` 双向相等,且**闭集里每个 type 都必须有 reducer case**
  (故意不接的要进豁免名单并写理由)。已做负例验证:摘掉 `case "message.delta"` → 立刻变红。
  ⚠️ 这道闸是**合仓(`1f2ee09`)之后才可能建**的 —— 之前两套词汇在两个仓里,机器够不着。

## 4. 请 core 做的事:一条命令

新增了 `tools/verify_agent_relay_live.py`(体例同 `tools/verify_goal_layer.py`)。
它把上面剩下的第 1 条自动化了:起一次**强制调只读工具**的 run,拉到终态,
分类事件,输出**已打码**的证据块。

```bash
cd ~/workspace/one-creator
git pull --ff-only

# ① 只读:先确认容器里这份代码是好的(不联网、不花 token)
docker exec oc-brain-mcp python3 /app/tools/verify_agent_relay_live.py --tier 0

# ② 真 run(会消耗 token,故要显式开 OC_PROBE_LIVE=1)
docker exec -e OC_PROBE_LIVE=1 oc-brain-mcp \
  python3 /app/tools/verify_agent_relay_live.py --json /tmp/relay.json
```

> ⚠️ 若 `/app` 不是仓在容器里的路径,请按实际路径调整并在回报里**写明实际路径**
> (`2026-08-02-core-catchup-deploy/004` 已经因为路径假设错过一次)。

**把 ② 的整段输出贴回来即可** —— 打码是脚本默认行为:key 只出长度、URL 去掉 userinfo、
**工具只出名字不出入参与结果**、正文有长度上限。贴之前仍请自己过一眼。

退出码有三档,别只看有没有报错:`0` 全过 / `1` 有失败 / `2` 无失败但有跳过(**跳过不等于通过**)。

### 另需重新部署座舱前端

§3 的修复动的是 `cockpit/web`,**必须重建并重发前端**才生效(`003-core-report` 已经踩过一次
"没重建镜像,发出去的是旧 bundle")。修复后的 `deploy-web.sh` 已会先 `docker compose build web`。

### 然后是那一条只有人能判的

前端重发后,登录座舱 → 行动面问一句(例:`列出当前有哪些项目`)→ 回报:
**能不能看到流式正文**(修之前一定看不到)、有没有工具卡、终态对不对。

## 5. 回报后 dev 侧会做什么

`002-dev-brief` §「回报后 dev 侧会做什么」列的退役动作**不变**,只是前提换了:
不再是"等第一次功能证据",而是"等 §4 那两条补齐"。
在补齐之前,**panel 本地编排器一行不动** —— 理由同前:别造出
「旧链路已拆、新链路未通」的空窗。而 §3 那个 bug 恰好说明这条纪律是对的:
如果按 002 的判断先拆了编排器,座舱会变成一个**答案永远是空白**的聊天框。
