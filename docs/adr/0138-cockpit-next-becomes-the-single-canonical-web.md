---
id: "0138"
title: "Cockpit Next 接管唯一 canonical Web 并退役 Legacy"
status: accepted
date: 2026-09-12
decision: "由 cockpit/web-next 接管 https://oc.enjoyapier.cloud，删除 Legacy cockpit/web、旧站 fallback 以及双产品发布和验证资产。"
why: "Next 已覆盖完整产品 Surface，且与 Legacy 应用源码无导入或复制依赖；继续保留两套前端会重复维护发布、测试和运维面，而不再提供独立产品价值。"
design_refs: [30-interfaces/cockpit, 80-verification/e2e]
deciders: [founder]
tags: [cockpit, web, delivery, migration, legacy]
project: "one-creator"
supersedes: ["0132"]
related_to: ["0071", "0091", "0122", "0131"]
---

# 0138. Cockpit Next 接管唯一 canonical Web 并退役 Legacy

## 决策

1. `cockpit/web-next` 是唯一 Cockpit Web 实现，并发布到 `https://oc.enjoyapier.cloud`。
2. `cockpit/web` 及其 UI contract、静态发布脚本、Legacy Nginx 配置和 fallback/cutover 脚本全部删除。
3. Next 不再接受 `VITE_LEGACY_ORIGIN`，unsupported 与连接故障只在当前产品内诚实呈现，不跳转旧站。
4. Panel、Gateway、共享 Contract、`frontend-core`、Tailscale sidecar 和 Omnigent Provider 边界保持不变。
5. 发布继续使用不可变 revision 目录和原子 `current` 指针；应用回滚必须选择上一份 Next revision，不能恢复已退役产品。

## 验收

- 仓库不存在 `cockpit/web`，CI、Compose、E2E manifest 和 Provider Journey 不引用它。
- canonical 发布构建 Next，并把 Nginx 的 `oc.enjoyapier.cloud` 站点指向 `/var/www/oc-cockpit-next/current`。
- Next 构建、lint、UI contract、系统 E2E 架构门及 Panel/Gateway 测试通过。
- 仓库中不存在活跃的 Legacy 发布、fallback、切换或回滚入口。