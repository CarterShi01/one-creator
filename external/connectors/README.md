# external/connectors/ — A 线感知连接器(ADR-0044)

> 三角色之一(见 [`docs/briefs/info-interaction-draft-design.md`](../../docs/briefs/info-interaction-draft-design.md)):**3a 感知连接器**(本目录,A 线入站事件,push→`handle_message`)。
> 另两角色:**3b 工具枢纽** `external/gateway/`(B 线)· **3c 工具叶子** `external/mcp/`。

## 连接器分工(每平台二选一,实测判据)

| 平台 | 走哪 | 为什么 |
|---|---|---|
| 飞书 / 企业微信 / QQ官方Bot / Slack / TG / Discord / LINE | **Hermes 原生 adapter**(在 vendor,不在本目录,配 env 启用) | 直连 `handle_message` 喂学习闭环 + 零新增进程 + 可移植;原生已覆盖 |
| **钉钉 / 微信公众号 / 个人微信** | **LangBot**(哑管,本目录) | 原生**没有**的三个中国平台,只有 LangBot 能接 |
| RSS / 信息流 | **RSSHub**(本目录) | Feed 生成,只读入站 |

**铁律:原生有就走原生;LangBot 只当"中国平台补丁"哑管。** LangBot reply 语义虽对等(`reply()`+`quote_origin`),但默认 2 容器 footprint + 把交互轮挡在脑外,凡原生能干的就别让它插手。其中钉钉最干净;公众号受微信 15s 超时拖累;个人微信走灰色 iPad 协议有封号风险(优先企业微信原生替代)。

---

## ⑤ 原生飞书入站激活 runbook(创始人执行 —— 两个阻塞需你定 + 你发消息)

> 现状:飞书入站走 LangBot(`oc-langbot`,app `cli_aaac0…` 长连接)→ inbox → `oc-inbox-watcher` 落卡。
> 目标:切到原生 `gateway/platforms/feishu.py` → `handle_message` → 信息交互官 profile → 原生回原群。

**✅ 已切换 + 真往返 VERIFIED(2026-06-23)**:停 LangBot → 原生 adapter 接管同 app → 真飞书 @bot 消息 →
原生收 → `default` profile 处理 → 回原群原线程。切换中发现镜像缺 `lark_oapi` 包(原生没启真因之一),
已烤进 `infra/build/hermes-agent/Dockerfile`(扛 force-recreate)。

**已验证的飞书激活配置(item 4:配置入 repo,密钥仍留 live .env):**

`docker-compose.yml`(hermes-agent service)—— 复用 LangBot 同 app 的 LARK 凭证:
```yaml
      - FEISHU_APP_ID=${LARK_APP_ID}
      - FEISHU_APP_SECRET=${LARK_APP_SECRET}    # 长连接模式不需 encrypt_key/verification_token
```

`~/.hermes/.env`(= `hermes-home/.env`,Hermes dotenv 加载;restart 生效不必 recreate):
```bash
FEISHU_GROUP_POLICY=allowlist
FEISHU_ALLOWED_USERS=<创始人 ou_id>            # 只放行创始人(本人/所在群)
FEISHU_HOME_CHANNEL=<MongoAI群 chat_id oc_...>  # 回复 fallback(脑默认回原群)
```

`infra/build/hermes-agent/Dockerfile`(持久化 lark-oapi):
```dockerfile
RUN uv pip install --python /opt/hermes/.venv/bin/python --no-cache lark-oapi
```

**切换/回滚:** 停 `oc-langbot oc-langbot-plugin-runtime` → `docker compose up -d --force-recreate hermes-agent`;
回滚=去掉 FEISHU_* + recreate + `docker start oc-langbot*`。备份 `config.yaml.bak-* / docker-compose.yml.bak-* / .env`。

> ⚠️ 现状走 `default` profile(基础聊天回复),「转发内容→自动评估报告」需绑 **信息交互官 charter**
> (`team/roles/info-interaction-officer.md`,见其底部一键 binding)才有。

## 信息交互官 profile charter(spec —— 待 founder 经 install-team 装,本轮不改 live roster 避免 CI 漂移)

```yaml
# team/roles/info-interaction-officer.md(roster 角色,tier=core/division=meta/hand=none 纯脑)
# 绑成 feishu/wecom/qq 等平台 adapter 的 orchestrator_profile。
charter: |
  你是「信息交互官」—— 大脑里专管【外部信息交互】的 profile。所有触发型事件(IM 来消息、
  RSS 新条目、SaaS webhook)汇到你决策。职责:
  1. 甄别:这条值不值得处理 / 谁发的(信任级)/ 什么类型(闲聊·内容素材·开放任务)。
  2. 路由:闲聊→直接回;内容素材→调 oc-content-intel workflow(VLM/读→评估报告→notebook);
     开放任务→decompose 落卡给工人。
  3. 回复:经原生 adapter 回原群原线程(reply_to anchor)。手不直接对外发,内容交回你。
  4. 门(对外经脑 RBAC):对外发布/敏感/不确定/撞7硬门 → kanban_block 等创始人批。
  访问控制:原生 allowed_group_users 白名单(只放行创始人在的群/创始人本人)。
```

## ⑥ 删旧自缝入站(依赖 ⑤ 验通后,先 stop 后 rm,可逆)

```bash
# 仅当 ⑤ 原生飞书往返验通、流量切干净后:
docker stop oc-inbox-watcher          # 先停(可逆)观察无影响
# 确认原生入站正常若干小时后再 rm + 清代码:
#   external/mcp/inbound/{oc_inbox_consume.py,router.py,policy.yaml,inbox,feishu_push.sh} → 删
#   oc-inbound-mcp(recall):按 §6 重估(原生 store 能答就删)
#   LangBot:降级为只接钉钉/公众号/个人微信,oc-forward 改 POST→原生 webhook adapter
```

## ⑦ agentgateway UI 暴露(创始人执行 —— 需 sudo + ACL,claude-user 够不到)

```bash
# 1. 暴露 UI(tailnet-only,照 webui/notebook 模式,需 sudo)
sudo tailscale serve --bg --https=9445 127.0.0.1:15000
#    → https://vm-0-13-ubuntu.tailc5ed2d.ts.net:9445 看 Admin UI/Playground
# 2. ★ACL:把端口 9445 授权给你的设备(规矩:ACL grant 必须显式加端口,同 9443/9444)
#    若要 CC/Codex 跨机连 MCP 端点,8955 也 serve+ACL 一份
```
⚠️ Admin UI 可写(能改 gateway 配置)。tailnet-only 不公网,但 tailnet 含 partner/Win VPS,它们也能改 —— 暴露与否你定。
