# System — OC 系统的数字孪生（基础设施 · 只记录）

> 这是**模板**（只示结构）。真实内容填到同目录 `system.local.md`（**无 IP**，跟项目走 track）。
> **它是 [`ambient.md`](ambient.md) 的孪生**：ambient = 创始人的物理世界；system = **OC 系统的物理世界**（机器 / 角色 / 安全区 / 服务落点）。同一套声明式机制、不同主体、不同消费者。
>
> **铁律照搬 ambient（务必守住）**：
> - **只记录，不推理**：只写"系统是什么"（事实/状态），不写判断 / 结论 / 建议。
>   任何"基于它的演进 / 提效 / 风险分析"都是**消费角色**的职能（`oc-revolution` 读它出提案），**不写回这里**。
> - **不写 IP/ACL/端口**：运维细节归 [`../docs/core-zone-firewall-baseline.local.md`](../docs/core-zone-firewall-baseline.local.md)（gitignored = 攻击地图）。本文只给**高空视图**（几台机、谁担什么、有无余量）+ 一个指针。
>   → 这样消费顾问读它做提效推理时，**够用且不接触攻击面**。
>
> 更新日期：YYYY-MM-DD

## 机器清单（节点 → 安全区 → OC 角色 → 状态/余量）
- （机器名 / 物理位置 → CORE | EXPOSED → 在 OC 里担什么 → live/在途，余量）

## 安全分区（拓扑，不写 IP）
- **CORE 私域**：（哪些节点、同一私 tailnet、公网入站策略）
- **EXPOSED**：（哪些节点、与 CORE 之间只经什么单向流）

## 关键服务落点（服务 → 哪台机 → 状态）
- （OC App / Hermes 实例 / Cockpit / WebUI / DERP / 外部 MCP / L3 工具…）

## 待接入 / 在途
- （新机接入、服务迁移、链路拆除…）

> 运维细节（IP / ACL / 端口 / 防火墙目标态）→ [`../docs/core-zone-firewall-baseline.local.md`](../docs/core-zone-firewall-baseline.local.md)（gitignored）。
