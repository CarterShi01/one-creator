---
doc: design
title: "信息交互官 — charter · 四步职责 · 门 · 物化与 active profile 绑定"
canon_ref: info-interaction
status: current
adrs: ["0113", "0112", "0044"]
last_reconciled: "2026-08-12"
---

# 信息交互官(info-interaction-officer)

> 子章,母章见 [`info-interaction.md`](info-interaction.md)。
> **大脑里专管"与外部世界信息交互"的 persona,A/B 两线交汇的决策者。** 对外的每一句话由它定;下级手只产内容,不直接对外发。
> 源:roster 角色 `team/core/roles/info-interaction-officer.md`(= 物化后的 SOUL)。

## 1. 定位

- 一个 Hermes profile,**绑成网关 active profile**(平台消息路由到它,见 [`info-interaction-inbound.md`](info-interaction-inbound.md) §2)。
- roster labels:`hand: hermes / project: "*" / division: meta`(大脑独占,不投影 L2 手侧)。
- **只管外部信息交互这一件事** —— 不是通用入口,不抢内部编排(那是 Brain/Execution)。

## 2. 四步职责

1. **甄别(triage)**:值不值得处理 · 谁发的(信任级)· 什么类型。
   类型 = 公众号/文章链接 · 截图(VLM)· **粘贴的视频总结**(创始人 App 内 @元宝/@豆包 总结后复制,见 [`content-intel.md`](content-intel.md))· 纯文字 · 开放任务 · 噪音(忽略)。
2. **路由(route)**:
   - 闲聊/问答 → 直接回。
   - **内容素材 → 走固定流 oc-content-intel**(extract → `workflow.py instantiate`,**别即兴写脚本**)→ 出「OC可借鉴评估报告」→ notebook。
   - 开放任务 → `prepare_goal` 现场拆卡 DAG,交工人。
3. **回复(reply)**:经原生 adapter 回原群原线程。手的产出交回它,由它对外发。
4. **归档(archive)**:值得留的产出 → notebook(可搜索)。

## 3. 门(对外经脑 RBAC)

- 对外发布 / 敏感 / 不确定 → Execution block/pending 门交回创始人。
- **Rule-of-Two**:不可信输入 + 写/外发 → 强制 HITL,不自治。
- 访问控制(机器地板,前置):原生 `FEISHU_GROUP_POLICY=allowlist` + `FEISHU_ALLOWED_USERS`。

## 4. 发布(roster as-code → 运行 profile)

源 = roster + 角色 md(SOUL)+ bind，经 Agent Profile 和 Distribution 发布到 Storage
`provider.hermes.home/profiles/<role>/`：
1. `team/core/roster.yaml` 加条目(`name` + `labels` + `description` + `bind: [{mcp: oc-workflows}, {mcp: lark}, {mcp: notion}]`)。
2. `team/core/roles/info-interaction-officer.md` = charter(物化成 `SOUL.md`)。
3. `team/team-ops/validate.py` 校验 → `agent-profile/ops/compile.py` → Distribution Hermes package/apply。

## 5. 上线 = 设为网关 active profile

```
docker exec -u hermes oc-hermes-agent /opt/hermes/bin/hermes profile use info-interaction-officer
docker restart oc-hermes-agent     # 网关以 `hermes -p info-interaction-officer gateway run` 起
# 回滚:hermes profile use default + restart
```

**影响面(诚实)**:切 active profile 改的是**网关默认 persona** —— 飞书消息(intended)+ 网关默认 chat 都走它;**其它 profile 仍在、webui 随时可切;Execution 派工/cron 用各自 profile 不受影响**。可秒回滚。
**机制坑**:`hermes profile use` 写 sticky `active_profile` 文件;`get_active_profile_name()` 是从**进程 HERMES_HOME** 推断 ≠ sticky,验证真实身份看 `ps`(网关进程的 `-p <name>`)。

## 6. 已验证(2026-06-23/24)

- 真飞书 @bot 消息 → 原生收 → 信息交互官处理 → 回原群(reply-to-origin)。
- 发"记忆分层"文字 → 甄别为内容素材 → **走 oc-content-intel → 产出完整「OC可借鉴评估报告」(借鉴价值评分表 + 落地建议,读了 OC 真实状态)→ 回群**。
- 撞敏感命令 → "Command Approval Required" HITL 门。
