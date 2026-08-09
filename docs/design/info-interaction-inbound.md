---
doc: design
title: "A线入站 — 原生 adapter · 单写者总线 · 连接器(原生/LangBot/RSSHub)"
canon_ref: info-interaction
status: current
adrs: ["0044"]
last_reconciled: "2026-08-08"
---

# A 线入站(触发型事件)

> 子章,母章见 [`info-interaction.md`](info-interaction.md)。
> **A 线 = 外部推事件 → 脑被唤醒。** 机制 = Hermes 原生 `handle_message`;归**信息交互官**独占(总线单写者)。

## 1. 原生 Hermes 平台 adapter(整条环原生)

**关键事实**:Hermes **原生就有 IM 平台 adapter**,整条「进站→脑→回原群」是原生的。
- 在 `vendor/hermes-agent/gateway/platforms/`:`feishu.py`(5144 行,WS 长连接+webhook+lark_oapi+im/v1 收发+卡片+`allowed_group_users`+per-profile 绑定)、`wecom.py`(企业微信)、`qqbot/adapter.py`(QQ)、`feishu_comment.py`,以及 slack/telegram/discord/line/mattermost/teams 等;**无微信个人/公众号/钉钉**。
- 环:`FeishuAdapter.handle_message(event)` → `_message_handler(event)`(派给绑定 profile 的脑)→ `_send_with_retry(reply_to=_reply_anchor_for_event(event))`(**回原群原线程**)。
- 加平台的原生路子:`gateway/platforms/ADDING_A_PLATFORM.md`(继承 `BasePlatformAdapter` + `ctx.register_platform()`,插件系统自动接管 config/env/discovery)。

**激活(飞书)**:`FEISHU_APP_ID/SECRET` env(WS 长连接模式不需 encrypt_key/verification_token)。验证见 [`content-intel.md`](content-intel.md) 与 ADR-0044。

## 2. 平台消息路由到「active profile」(per-profile 网关)

- Hermes 是**每 profile 一个 s6 网关服务**(`main-hermes/run`=`sleep infinity` 占位,per-profile gateways 动态注册;`02-reconcile-profiles` 启动时建服务槽)。
- 平台消息路由到**网关进程的 active profile**(`get_active_profile_name()`,从进程 HERMES_HOME 推断)——**不是** kanban 的 `orchestrator_profile`(那是 kanban 段,与平台路由无关)。
- 切 active profile = `hermes profile use <name>`(写 sticky `~/.hermes/active_profile`)+ 重启 → 网关进程以 `hermes -p <name> gateway run` 起。**验证看 `ps`,不是 `get_active_profile_name()`**(后者按当前进程 HERMES_HOME 推断,独立 exec 上下文会误显 default)。

## 3. 总线单写者纪律

**IM 总线必须单一所有者**,否则 N 个手抢回同一群=竞态/重复回。同 kanban:**board 单写者**(脑/dispatcher),手只 `work_context` 读 + `work_signal` 报,**从不直接写板**。
→ 信息交互官独占 A 线总线;下级手**不碰原生 adapter**(正确隔离,非缺陷)。

## 4. 连接器分工(每平台二选一)

| 平台 | 走哪 | 为什么 |
|---|---|---|
| 飞书 / 企微 / QQ官方Bot / Slack / TG / Discord / LINE | **Hermes 原生 adapter**(配 env 启用) | 直连 `handle_message` 喂学习闭环 + 零新增进程 + 可移植 |
| **微信个人 / 公众号 / 钉钉** | **LangBot**(哑管,`external/mcp/langbot/`) | 原生**没有**的中国平台,只有 LangBot 能接 |
| RSS / 信息流 | **RSSHub**(`external/mcp/rsshub/`) | Feed 生成,只读入站 |

**铁律:原生有就走原生;LangBot 只当"中国平台补丁"哑管。**
- LangBot reply 语义虽对等(`reply()`+`quote_origin`),但默认 **2 容器** footprint + 把交互轮挡在脑外(断学习闭环),凡原生能干的就别让它插手。其中**钉钉**最干净(官方 adapter);**公众号**受微信 15s 被动回复硬超时,与异步脑天然不合;**个人微信**走灰色 iPad 协议(Gewechat 已死、WeChatPadPro 非官方)+ Redis/DB + 封号风险,**优先用企业微信原生替代**。
- LangBot 当哑管的归一化路:`oc-forward` 插件 → POST 到原生 `gateway/platforms/webhook.py` → `handle_message`(收敛进同一条原生总线)。
- 历史:曾自缝 LangBot 当**飞书**前门 + inbox + watcher + consumer(ADR-0042/0043),是**不知道原生飞书 adapter 存在而重造**;现已删(见 ADR-0044 / `content-intel.md`),LangBot 降级。

## 5. 访问控制(确定性安全地板,前置于脑判断)

原生平台 allowlist(env,机器门,不靠脑自觉):
```
FEISHU_GROUP_POLICY=allowlist        # 群消息策略
FEISHU_ALLOWED_USERS=<创始人 ou_id>  # 只放行创始人(本人/所在群)
```
(测试期可临时 `FEISHU_GROUP_POLICY=open` + `GATEWAY_ALLOW_ALL_USERS=true`,验通即收紧。)
ADR-0043 的薄路由器(信任分级/Rule-of-Two)收编进信息交互官 charter + 此原生 allowlist。

## 6. 回复 = 回原群原线程;下级手只读+经脑回

- 信息交互官经**原生 adapter** 回原群原线程(`reply_to=anchor`,从消息上下文取 chat_id,非 home channel)。
- **下级手共享 IM 的方式**(不碰总线):

| 手要干啥 | 走哪(共享) |
|---|---|
| **发**独立 IM 消息 / 读写文档 | `lark-mcp`(B 线工具,经枢纽) |
| **读**入站历史("某群最近啥") | 原生 message store(自缝入站的退役是**意图已定、存量未清**:`external/mcp/inbound/` 的 router.py/selftest/README 与 rsshub 侧对 `recall_inbound` 的引用仍在,待出清) |
| **线程内回复**原消息 | **手不做** → 结果交回信息交互官,由总线主(脑)回原群 |

> 手想绕过脑直接回原群——结构上做不到(adapter 不共享)。这是特性,不是缺陷 =「对外决策归脑」。
