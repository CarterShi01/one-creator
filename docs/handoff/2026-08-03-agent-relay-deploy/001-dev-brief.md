---
ticket: 2026-08-03-agent-relay-deploy
seq: 001
side: dev
---

# Agent 中继上线 —— 座舱接后台 Hermes Gateway · 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 这次要什么

**先探测,再决定要不要放流量。** 本单前半是**只读探测**(六条 curl,不改配置不重启);
后半才是部署。**探测没过就别做后半** —— 那样只会得到一个"页面在但一按就 502"的假上线。

背景一句话:座舱新增了一条链路 —— 浏览器 ←SSE← panel ←MCP← brain-mcp ←HTTP `/v1`←
Hermes Gateway(:8642)。此后**「问 OC / 让 OC 干活」全部路由到后台那个真 agent**,
座舱自己只做导航与讲解。设计见 [`docs/design/3-surfaces/surfaces.md`](../../design/agent-relay.md)。

> 📮 **本单吸收了 [`2026-08-01-hermes-gateway-probe/001-dev-brief.md`](../2026-08-01-hermes-gateway-probe/001-dev-brief.md)
> 里仍未回答的部分。** 那单发出至今无回报,而它问的三件事现在是**这条链路能不能通的硬前置**。
> 那个单子可以就此关掉,回报写在**本单**里即可(别再回去改那边)。
>
> ⚠️ 那份旧 brief 第 55 行写的是 `cd ~/one-creator`,**核心机上实际是 `~/workspace/one-creator`**
> (见 `2026-08-02-core-catchup-deploy/004`)。本单已用正确路径。

## 基于哪个 commit

```
one-creator@081ab24   Gateway 中继:native/gateway + 7 个 MCP 工具 + 闸门 + 41 项自测
oc-cockpit@1fc0cb2    行动面接后台:/api/agent/runs* 五条路由 + 轮询→SSE + AgentChat
```

两个仓都要拉。**私域先、座舱后**(座舱依赖那 7 个 MCP 工具存在)。

## 请 core 执行

⚠️ **先读 §「密钥红线」再执行。**

### A. 只读探测(不改任何配置,不重启任何服务)

```bash
cd ~/workspace/one-creator
git pull --ff-only

# ── A1 ★最可能卡在这★ key 是不是空的
#    compose 是 ${API_SERVER_KEY:-},默认空;空则 /v1/* 全部 401
#    ★只报长度,绝不贴值★
docker exec oc-hermes-agent sh -lc \
  'if [ -n "$API_SERVER_KEY" ]; then echo "API_SERVER_KEY=SET len=${#API_SERVER_KEY}"; else echo "API_SERVER_KEY=EMPTY"; fi'

# ── A2 /health 无鉴权,先探活
docker exec oc-hermes-agent \
  curl -s -o /dev/null -w 'health=%{http_code}\n' http://127.0.0.1:8642/health

# ── A3 ★决定拓扑★ brain-mcp 容器够不够得到 gateway
#    8642 不发布到宿主,只在 hermes-net 内网可达;够不到则整条中继不成立
docker exec oc-brain-mcp sh -lc \
  'curl -s -o /dev/null -w "brain-mcp->gateway health=%{http_code}\n" http://hermes-agent:8642/health' \
  || echo 'FAILED: brain-mcp 容器内无 curl 或网络不通'

docker inspect -f '{{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{end}}' \
  oc-hermes-agent oc-brain-mcp

# ── A4 ★本单核心产出★ 打一次真实 run,抓事件名序列
#    这是唯一能确认「事件字段名到底叫什么」的办法(上游 RFC 没钉死)
docker exec oc-hermes-agent sh -lc '
  RUN=$(curl -s -X POST http://127.0.0.1:8642/v1/runs \
        -H "Authorization: Bearer $API_SERVER_KEY" \
        -H "Content-Type: application/json" \
        -d "{\"message\":\"只回答两个字:收到\"}" )
  echo "START_RESPONSE=$RUN"
  RID=$(echo "$RUN" | python3 -c "import sys,json;print(json.load(sys.stdin).get(\"run_id\",\"\"))" 2>/dev/null)
  echo "run_id=$RID"
  [ -z "$RID" ] && { echo "FAILED: 没拿到 run_id"; exit 1; }
  sleep 6
  curl -s -H "Authorization: Bearer $API_SERVER_KEY" \
       "http://127.0.0.1:8642/v1/runs/$RID/events" | head -c 3000
  echo
'
```

**A4 跑完请停下来,把结果贴回 `002-core-report.md`。** 下面的 B 段等我确认字段名之后再做
—— 除非 A1–A4 全绿,那可以直接往下走。

### B. 部署(A 段全绿才做)

```bash
cd ~/workspace/one-creator

# B1 给 brain-mcp 注入 gateway 地址与 key
#    ★ 只加这两行到根 .env,不要动别的
grep -q '^OC_HERMES_GATEWAY_URL=' .env || echo 'OC_HERMES_GATEWAY_URL=http://hermes-agent:8642' >> .env
grep -q '^OC_HERMES_GATEWAY_KEY=' .env || echo 'OC_HERMES_GATEWAY_KEY=${API_SERVER_KEY}' >> .env

# ⚠️ compose 不会展开 .env 里的 ${...}。若上面第二行写进去是字面量,
#    请手工把它改成与 API_SERVER_KEY 相同的值(**别贴值到回报里**)。
#    确认方式(只看布尔):
grep -c '^OC_HERMES_GATEWAY_KEY=.\+' .env

# B2 把这两个变量传给 brain-mcp 服务
#    检查 docker-compose.yml 的 brain-mcp 段 environment 里有没有这两项;
#    没有就加上(与 HERMES_HOME 那几行并列):
#      - OC_HERMES_GATEWAY_URL=${OC_HERMES_GATEWAY_URL:-}
#      - OC_HERMES_GATEWAY_KEY=${OC_HERMES_GATEWAY_KEY:-}
grep -n 'OC_HERMES_GATEWAY' docker-compose.yml || echo '需要手工加上面两行'

# B3 重建 brain-mcp,并跑契约门
docker compose up -d brain-mcp
docker compose exec brain-mcp /opt/hermes/.venv/bin/python \
  /one-creator/brain-mcp/tests/selftest_agent_relay.py
docker compose exec brain-mcp /opt/hermes/.venv/bin/python \
  /one-creator/brain-mcp/tests/selftest_layering.py

# B4 座舱侧
cd ~/workspace/oc-cockpit && git pull --ff-only
# 按你现有的座舱发布方式重建 panel + web(tools/release-cockpit.sh 或你惯用的那条)
```

## 怎么算成功

请在 `002-core-report.md` 里回这几项(**其余一概不用贴**):

| # | 期望 | 请贴回 |
|---|---|---|
| A1 | `API_SERVER_KEY=SET len=NN` | **只贴这一行**(SET/EMPTY + 长度) |
| A2 | `health=200` | 那一行 |
| A3 | `health=200`,且两容器共有 `hermes-net` | 两行输出 |
| **A4** | 200 + 一串事件 | **`START_RESPONSE` 与 events 的前 3000 字节原样贴回** ← 本单核心 |
| B3 | 两个 selftest 全绿 | 各自末两行 |

**A4 我最关心三件事**,回报时不用你判断,原样贴我自己看:

1. `POST /v1/runs` 返回体里,run 的 id 字段到底叫 `run_id` 还是别的;
2. events 响应里,外层是 `{"events":[...], "cursor":"..."}` 还是别的形状;
3. `token.delta` 这类事件的正文放在 payload 的哪个键(`delta`? `text`? `content`?)。

第 3 条是唯一我**猜**着写的地方 —— 现在四个键都认,拿到真样本就收敛成一个。

## 怎么算失败(以及失败时请额外贴什么)

| 症状 | 结论 | 额外贴 |
|---|---|---|
| A1 = `EMPTY` | **整条路不通,B 段别做** | 说明根 `.env` 里有没有这一项(**只说有/无,不要贴值**)。需要先决定 key 怎么签发 |
| A2 ≠ 200 | gateway 没起来 | `docker logs oc-hermes-agent 2>&1 \| grep -i 'api server' \| tail -3` |
| A3 不通 | **中继落点不成立**,设计要改 | `docker network inspect hermes-net --format '{{range .Containers}}{{.Name}} {{end}}'` |
| A4 返回 401 | key 无效 | 状态码 + 响应体前 5 行(若含密钥请打码) |
| A4 返回 404 | 该 pin 没有 `/v1/runs` | 改跑 `curl -s -o /dev/null -w '%{http_code}\n' :8642/v1/models`,贴状态码 |
| B3 红 | 我的代码有问题 | 失败那几行 + 前后各 ~10 行 |

> 日志按 handoff/README §5.1:**最小可诊断片段,单次超 100 行就是超了。**

## 密钥红线

- **`API_SERVER_KEY` 的值一次都不许出现在回报里。** 上面命令都在容器内用 `$API_SERVER_KEY`
  展开,贴命令本身不泄露;但**贴 `docker exec oc-hermes-agent env` 会**,别贴。
- B1 那两行写进 `.env` 之后,**不要 `cat .env`**。要确认只用上面那条 `grep -c`(只出数字)。
- 若不慎贴出:按 README §5.3 —— **先轮换再说**(改 `.env` 的 `API_SERVER_KEY` 并
  `docker compose up -d hermes-agent`),git 历史抹不掉。

## 已知风险 / 不可逆动作

- **A 段全部只读**,无写、无重启、无配置修改。A4 会真起一个 agent run,消耗少量 token
  —— 提问已压到最短(「只回答两个字」)。
- ⚠️ **A4 若该 pin 的 `/v1/runs` 有并发限制,可能挤占正在跑的看板 worker。**
  当前若有在飞的卡,请等它们跑完再执行 A4,或跳过并注明「为避让在飞 run 跳过」。
- **B1 改根 `.env`、B2 改 `docker-compose.yml`、B3 重启 brain-mcp** —— 这三步有副作用。
  brain-mcp 重启期间座舱快照会短暂不可用(秒级),看板 dispatcher 不受影响。
- **本次不动 hermes-agent、不动网关、不改 ACL、不碰 8642 的端口发布。**
  座舱新增的面全部走既有 `/mcp` 隧道,**不新增任何对外暴露**。
- 回滚:`git checkout <上一个 sha>` + `docker compose up -d brain-mcp` 即可;
  `.env` 里那两行留着无害(URL 没配时代码走「未接入」分支,不报错)。

## 这些答案会决定什么(给 core 的上下文,不用动手)

| 回报 | 影响 |
|---|---|
| A1 EMPTY | 需要先定 key 的签发与存放,才谈得上后面 —— 这是唯一可能让整条设计停摆的一条 |
| A3 不通 | brain-mcp 中继方案不成立,要在「绑 tailnet IP」与「另开 tunnel」之间重选,两者都新增暴露面 |
| A4 字段名与我猜的不同 | 我把 `useAgentRun.ts::textOf()` 收敛成真实键名;**前端其余一行不用改** |
| A4 里没有 `approval.requested` | 审批卡暂时用不上(不影响主流程),但要在设计文档里记一笔 |
