---
id: "0131"
title: "Cockpit Next 当前产品范围收敛为桌面 Web 与可安装移动 Web"
status: accepted
date: 2026-09-04
decision: "Cockpit Next 当前只交付桌面 Web 与同一响应式产品的可安装移动 Web（PWA）。Capacitor/iOS、Tauri/Windows、原生签名与商店更新通道延期；迁移的原生验收条款由本决策替代，但 canonical 域名切换仍必须由 Founder 明确批准。"
why: "当前目标是先把同一套业务 Surface、Authority 和路由在 Web 与手机应用上完整闭环。继续维护尚未形成独立产品价值的操作系统容器会分散质量、切换和日常使用的注意力。"
design_refs: [cockpit, delivery, verification]
deciders: [founder]
tags: [cockpit, web, pwa, mobile, delivery, migration]
project: "one-creator"
superseded_by: null
depends_on: []
related_to: ["0071", "0091", "0122", "0132"]
---

# 0131. Cockpit Next 当前产品范围收敛为桌面 Web 与可安装移动 Web

## 决策

1. 桌面浏览器和可安装 PWA 是当前两个产品形态；二者共用 25 个 Surface、路由、Account、API、SSE、
   Provider 边界和发布物，不建立第二套移动业务模型。
2. 移动应用使用响应式 Shell、safe-area、完整导航、浏览器生命周期与 fail-closed 离线状态；Service
   Worker 只缓存静态 Shell，永不缓存 `/api/*` Authority 响应。
3. Capacitor/iOS 和 Tauri/Windows 的工程、依赖、签名、权限与商店更新不进入当前仓库和验收结论。需要
   重启原生交付时，必须有新的 Founder 范围决策与设备验收条件。
4. 原迁移计划中的 iOS/Windows M10/M11 和原生专项 M12 门槛在当前发布中记为“被范围决策替代”，不是
   “已通过”。其余 parity、路由、a11y、性能、安全、供应链与回退门槛继续执行。
5. 此范围收敛不等于授权切换正式域名。`oc.enjoyapier.cloud` 指向 Next 前，仍需要 Founder 明确批准；
   未批准时只允许更新 `oc-next` 候选和准备可执行回退入口。其后 ADR-0132 进一步决定当前不做该切换，
   保持 `oc-next` 为独立产品入口。

## 验收

- 桌面与 390px 手机宽度可完成同一核心业务旅程；手机端 Knowledge/System 可直接到达。
- PWA manifest、192/512 图标、离线页和安全更新策略可验证。
- 25 个 Surface 与 55 个 Action 不因平台产生第二份状态机或 Authority。
- 仓库不存在当前发布使用的 iOS/Windows 容器或原生依赖。
- 发布收据明确区分“技术候选完成”“Founder 体验接受”和“canonical 切换批准”。
