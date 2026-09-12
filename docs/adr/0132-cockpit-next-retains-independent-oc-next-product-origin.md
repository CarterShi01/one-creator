---
id: "0132"
title: "Cockpit Next 保持独立 oc-next 产品入口，不切换 Legacy 正式域名"
status: superseded
date: 2026-09-04
decision: "将 https://oc-next.enjoyapier.cloud 保持为 Cockpit Next 的独立产品入口；https://oc.enjoyapier.cloud 继续承载现有 Cockpit。本阶段取消 canonical 域名切换、oc-legacy 回退域名和 Legacy 退役，不把已暂存但未激活的 canonical artifact 视为线上版本。"
why: "Founder 明确选择先保持当前 oc-next 形态。Next 已作为新产品完成桌面 Web 与可安装移动 Web 的功能和质量闭环；为一次不再需要的域名接管继续引入 DNS、证书、切换和观察窗口，只会增加运行风险而不增加当前产品价值。"
design_refs: [cockpit, delivery, verification]
deciders: [founder]
tags: [cockpit, web, pwa, delivery, origin, migration, legacy]
project: "one-creator"
superseded_by: "0138"
depends_on: ["0131"]
related_to: ["0071", "0091", "0122"]
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0138](0138-cockpit-next-becomes-the-single-canonical-web.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0132. Cockpit Next 保持独立 oc-next 产品入口，不切换 Legacy 正式域名

## 决策

1. `https://oc-next.enjoyapier.cloud` 是 Cockpit Next 当前产品入口，继续以不可变 release 目录和原子
   `current` 指针发布桌面 Web 与可安装移动 Web。
2. `https://oc.enjoyapier.cloud` 保持现有 Cockpit，不改变其静态根、Nginx 站点、证书或登录入口。
3. 不创建 `oc-legacy.enjoyapier.cloud`，不执行 canonical cutover，也不启动 Legacy 观察/退役周期。旧产品
   是否在未来退役，必须由新的 Founder 决策重新立项，不能由本次迁移计划自动推导。
4. 已暂存在北京机 immutable release 目录中的 `m13-20260904a` 是按 canonical/Legacy 回退 origin 编译的
   未激活演练产物，只保留为审计证据，不得发布到 `oc-next`。
5. 原 M13“正式域名切换与 Legacy 退役”步骤由本决策取消。M13 的当前收尾定义改为：确认 M12 完整产品
   版本继续在 `oc-next` 提供服务、两个域名互不改动、切换资产处于 dormant 状态、设计与发布记录一致。
6. 若未来重新考虑域名接管，必须重新确认 DNS、证书、登录、回退、候选 revision 和观察周期，并再次取得
   Founder 明确批准；现有 dormant 脚本不能单独构成授权。

## 验收

- `oc-next.enjoyapier.cloud` 公开返回当前已验收的独立产品 revision，API、深链、PWA、Provider SSO 与安全头保持可用。
- `oc.enjoyapier.cloud` 仍返回 Legacy 标题与健康 API；没有 `oc-legacy` DNS 或站点。
- 北京机 Next `current` 指针指向独立 origin 构建；formal-origin `m13-20260904a` 只存在于未激活 release
  目录，不能被普通 Next 发布流程选中。
- canonical cutover runbook 和脚本明确标记 dormant/Founder-gated，日常部署不会调用它们。
- M13 回执明确记录这是范围决策后的完成，不宣称发生过 canonical 切换或 Legacy 退役。
