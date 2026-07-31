---
ticket: 2026-08-01-hermes-gateway-probe
seq: 001
side: dev
---

# Hermes Gateway `/v1/*` 可用性探测 — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 这次要什么

**只读探测,不改任何配置、不重启任何服务。** 六条事实,决定 [`docs/design/action-plane.md`](../../design/action-plane.md)
里「行动面走 Hermes Gateway」这条路成不成立。

背景一句话:cockpit 要加一个主动动作面(行动 tab),深层推理不自建、改走 Hermes 的
OpenAI-兼容 API server(`/v1/runs` + SSE + approval)。从 `docker-compose.yml` 已能确认它
**开着**(`command: gateway run` + `API_SERVER_ENABLED=true`),但有三件事只有核心机上才知道。

## 基于哪个 commit

```
one-creator@bf1cecb   + 本 brief 所在提交(只加 docs/design/action-plane.md 与本文件,无代码改动)
oc-cockpit@f55ea45    本单不涉及,不必动
```

> 本单**不需要部署、不需要重启**。`git pull` 只是为了拿到本 brief 与设计文档作背景。

## 请 core 执行

⚠️ **先读 §「密钥红线」再执行。**

```bash
cd ~/one-creator          # 按你的实际路径
git pull --ff-only

# ────────────────────────────────────────────────────────────
# ① 容器活着 + API server 起来了(贴 3 行以内)
# ────────────────────────────────────────────────────────────
docker ps --filter name=oc-hermes-agent --format '{{.Names}}\t{{.Status}}'
docker logs oc-hermes-agent 2>&1 | grep -i 'api server' | tail -3

# ────────────────────────────────────────────────────────────
# ② API_SERVER_KEY 是否非空 —— ★只报长度,绝不贴值★
#    compose 是 ${API_SERVER_KEY:-},默认空;空则 /v1/* 全部 401
# ────────────────────────────────────────────────────────────
docker exec oc-hermes-agent sh -lc \
  'if [ -n "$API_SERVER_KEY" ]; then echo "API_SERVER_KEY=SET len=${#API_SERVER_KEY}"; else echo "API_SERVER_KEY=EMPTY"; fi'

# ────────────────────────────────────────────────────────────
# ③ /health 无鉴权,先探活
# ────────────────────────────────────────────────────────────
docker exec oc-hermes-agent \
  curl -s -o /dev/null -w 'health=%{http_code}\n' http://127.0.0.1:8642/health

# ────────────────────────────────────────────────────────────
# ④ ★本单最重要★ 能力清单全文(它是机读的,请原样贴回)
# ────────────────────────────────────────────────────────────
docker exec oc-hermes-agent sh -lc \
  'curl -s -H "Authorization: Bearer $API_SERVER_KEY" http://127.0.0.1:8642/v1/capabilities' \
  | python3 -m json.tool

# ────────────────────────────────────────────────────────────
# ⑤ ★决定拓扑★ cockpit-bot 容器够不够得到 gateway
#    (8642 不发布到宿主,只在 hermes-net 内网可达)
# ────────────────────────────────────────────────────────────
docker exec oc-brain-mcp-cockpit-bot sh -lc \
  'curl -s -o /dev/null -w "cockpit-bot->gateway health=%{http_code}\n" http://hermes-agent:8642/health' \
  || echo 'FAILED: cockpit-bot 容器内无 curl 或网络不通'

docker inspect -f '{{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{end}}' \
  oc-hermes-agent oc-brain-mcp-cockpit-bot

# ────────────────────────────────────────────────────────────
# ⑥ runlog-export 插件到底开没开
#    compose 注释说它存在且 opt-in,CLAUDE.md 说「待建」—— 两者矛盾,以运行时为准
# ────────────────────────────────────────────────────────────
docker exec oc-hermes-agent sh -lc \
  'sed -n "/^plugins:/,/^[a-z]/p" /home/hermes/.hermes/config.yaml' || echo 'config.yaml 无 plugins 段'
ls -1 hermes-home/memories/runlogs 2>/dev/null | head -5 || echo 'runlogs/ 不存在'

# ────────────────────────────────────────────────────────────
# ⑦ 端到端一次真实 run:耗时 + 事件名序列
#    最短提问,只为量延迟与对账事件名。跑不动就跳过,并说明卡在哪一步
# ────────────────────────────────────────────────────────────
docker exec oc-hermes-agent sh -lc '
  t0=$(date +%s)
  RUN=$(curl -s -X POST http://127.0.0.1:8642/v1/runs \
        -H "Authorization: Bearer $API_SERVER_KEY" \
        -H "Content-Type: application/json" \
        -d "{\"input\":\"只回答两个字:收到\"}" \
        | python3 -c "import sys,json; print(json.load(sys.stdin).get(\"run_id\",\"\"))")
  echo "run_id=$RUN"
  [ -z "$RUN" ] && { echo "FAILED: 没拿到 run_id"; exit 1; }
  timeout 180 curl -sN -H "Authorization: Bearer $API_SERVER_KEY" \
        http://127.0.0.1:8642/v1/runs/$RUN/events | grep -E "^event:|^id:" | head -40
  echo "elapsed=$(( $(date +%s) - t0 ))s"
'
```

## 怎么算成功

请在 `002-core-report.md` 里回这六项(**其余一概不用贴**):

| # | 期望 | 请贴回 |
|---|---|---|
| ① | 容器 `Up`,日志有 `API server listening on http://0.0.0.0:8642` | 那 1~3 行原文 |
| ② | `API_SERVER_KEY=SET len=NN` | **只贴这一行**(SET/EMPTY + 长度) |
| ③ | `health=200` | 那一行 |
| ④ | 200 + JSON | **`/v1/capabilities` 全文**(它是本单的核心产出) |
| ⑤ | `health=200`,且两容器共有 `hermes-net` | 两行输出 |
| ⑥ | 有无 `runlog-export`;`runlogs/` 有无文件 | plugins 段 + `ls` 结果 |
| ⑦ | 一串 `event:` 名 + `elapsed=NNs` | 事件名序列 + 耗时 |

④ 里我最关心这几个 flag,回报时可以顺手圈一下有没有:

```
run_submission · run_status · run_events_sse · run_stop · run_approval_response
approval_events · tool_progress_events
session_chat · session_chat_streaming · session_fork · session_model_lock
```

以及 `endpoints` 表里**有没有 clarify / steer / queue_message 这类端点** —— 这条决定行动面能不能
做到与 webui chat 的能力对齐(设计文档 §5.10 把它标成了红色缺口)。

## 怎么算失败(失败时请额外贴什么)

| 症状 | 额外贴 |
|---|---|
| ② 是 `EMPTY` | **不用继续跑 ④⑦**(必然 401)。直接回报,并说明根 `.env` 里有没有这一项(**只说有/无,不要贴值**) |
| ④ 返回 401 | `curl` 的 `-w '%{http_code}'` + 响应体前 5 行(通常不含密钥,若含请打码) |
| ④ 返回 404 | 说明该 pin 没有 `/v1/capabilities` → 请改跑 `curl -s -o /dev/null -w '%{http_code}\n' :8642/v1/models` 与 `:8642/v1/runs`(POST 空 body),把两个状态码贴回 |
| ⑤ 不通 | `docker network inspect hermes-net --format '{{range .Containers}}{{.Name}} {{end}}'` |
| ⑦ 超时/挂住 | 中断即可,贴 `docker logs oc-hermes-agent --tail 30`,并说明卡在 POST 还是 SSE |

> 日志按 handoff/README §5.1:**最小可诊断片段,单次超 100 行就是超了。**

## 密钥红线

- **`API_SERVER_KEY` 的值一次都不许出现在回报里。** 上面所有命令都是在容器内用 `$API_SERVER_KEY`
  展开,粘贴命令本身不会泄露;但**贴 `docker exec oc-hermes-agent env` 会**,所以别贴。
- 若不慎贴出:按 handoff/README §5.3 —— **先轮换再说**(改 `.env` 里的 `API_SERVER_KEY` 并
  `docker compose up -d hermes-agent`),`git history` 抹不掉。
- ⑥ 的 `config.yaml` 只截 `plugins:` 段,别贴全文(同目录有 `.env` 与凭证)。

## 已知风险 / 不可逆动作

- **无写操作、无重启、无配置修改。** ⑦ 会真实起一个 agent run,消耗少量 token —— 提问已压到最短。
- ⑦ 若该 pin 的 `/v1/runs` 有并发/配额限制,可能挤占正在跑的看板 worker。**若当前有在飞的卡,
  请等它们跑完再执行 ⑦**,或直接跳过 ⑦ 并注明"为避让在飞 run 跳过"。
- ⑤ 只是 `curl /health`,不触发任何 agent 行为。

## 这些答案会决定什么(给 core 的上下文,不用动手)

| 回报 | 影响 |
|---|---|
| ② EMPTY | 整条路暂时不通 → 需要先决定 key 怎么签发/存放,才谈得上后面 |
| ④ 无 `run_approval_response` | 审批必须全部前移到 cockpit 侧(设计文档 §5.6 本来就这么画,但会失去 Hermes 原生工具的审批粒度) |
| ④ 无 `session_chat_streaming` | 会话历史得 cockpit 自己带 → 「会话 = 一张 Hermes Card」的备选方案要转正 |
| ④ 无 clarify / steer | 行动面的「意图澄清」只能用 cockpit 自建轮次模拟,与 webui chat 的能力对齐会留缺口 |
| ⑤ 不通 | brain-mcp 中继方案不成立 → 要重新在「绑 tailnet IP」与「另开 tunnel」之间选,且两者都新增暴露面 |
| ⑥ 已开 | `CLAUDE.md` 里「runlog 待建、这一档没有落点」那段是**过时的**,需上浮更正 |
