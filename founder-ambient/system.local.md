# System — OC 系统的物理世界（数字孪生 · 只记录 · 无 IP）

> 结构照 [`system.md`](system.md) 模板。**只记录事实，不写判断**（推理归 `oc-revolution`）。
> IP / ACL / 端口细节 → [`../docs/core-zone-firewall-baseline.local.md`](../docs/core-zone-firewall-baseline.local.md)（gitignored）。
> 更新日期：2026-08-12

## 机器清单（节点 → 安全区 → OC 角色 → 状态/余量）

1. **控制与数据主机 / Ubuntu 主控机（新加坡云）** — CORE — **中枢**：Brain MCP（控制中心）+ Storage（统一托管）+ Hermes Resident Provider/Hand + Cockpit/Hermes WebUI + CC（设计权威 + repo 权威）。**当前也兼任 DERP 中继**（墙内 iPhone 进 tailnet 的桥）。 — live；**2 核 7.4G，已满载**（装不下第二套控制栈）。
2. **Windows 手 VPS（新加坡）** — CORE — **执行/工作机**：Codex 第二只手（worker）+ 四层万能手 MCP（a-win UIA / a-browser / a-cu computer-use）；装 app / 登录态。对大脑**只读·只够到手面端口**（worker 降权，防 pivot）；对 repo 只读。 — live。
3. **Mac（本机笔记本）** — CORE — **个人主交互机**：经 tailscale 上 webui / notebook；Obsidian 同步端。 — live。
4. **iPhone（墙内）** — CORE — **移动操控**：Happy 操控 CC + 飞书通知/审批；经 DERP 中继进 tailnet。 — live。
5. **Ubuntu L3 承载机（新加坡云，`vm-4-13-ubuntu`，2核/1.9G/59G，Docker 未装）** — CORE — **L3 工具承载机**：私域 Dify + 自定义 MCP + 重型 L3，**大脑机驱动（消费 + 部署）**。 — **已入 tailnet（2026-06-30，同 tailnet 已验）；大脑机/CC agent → L3 SSH 已验通（经宿主 socat 中转,端口 2223,B 路径）；防 pivot 实测 L3 够不到大脑；✅ 公网口已删（tailnet-only，仅留可选 41641/udp + 腾讯云 VNC 后门）；✅ L3 栈：Docker v29.6 + swap 4G(swappiness 10)；**私域 Dify 1.15.0 已部署**（12 容器 healthy，pgvector，端口 80，restart:always，只 OC 核心调，`/install`=200，**管理员账号已建**）；✅ brain+Mac+Windows→L3:80 ACL；✅ **模型 provider 已配并 active（LKEAP `hy3-preview`/tc-code，OpenAI 兼容，凭证验证通过）**；⏳ OC 核心↔Dify 运行时接线（把 Dify 当 L3 工具注册进 Hermes）待做**。

> **另有（不算核心）**：北京一台**暴露测试 VPS** — EXPOSED — 隔离区，不进核心 tailnet、对 GitHub 只读；与 CORE 两区只经 GitHub 单向流。

## 安全分区（拓扑，不写 IP）

- **CORE 私域**：上面 1–5（新加坡三机 + Mac + iPhone），同一私有 tailnet，**公网入站零暴露**，唯一公网面 = DERP 中继（在大脑机，规划迁独立机后归零）。SSH / RDP / webui / MCP 全走 tailnet。手（Windows）**绝不能 SSH / 打大脑管理面**（硬不变式，ACL test 强制）。
- **EXPOSED**：北京测试 VPS，不进核心 tailnet；CORE ↔ EXPOSED 只经 GitHub 单向流，测试机不可回攻核心。

## 关键服务落点（服务 → 哪台机 → 状态）

- **Brain MCP 控制中心**（Hand / Cockpit 统一业务面）→ 主控机 — live
- **Storage root**（业务 stores + Central Desk + 受管 Provider Home）→ 主控机 — live
- **Hermes Resident Provider/Hand（唯一常驻实例）** → 主控机 — live
- **Cockpit + Hermes WebUI**（OC 座舱 + Provider 原生交互面）→ 主控机 — live
- **DERP 中继** → 大脑机 — live（**P0：证书自动续期待修；规划迁独立机 → 大脑公网面归零**）
- **四层 MCP**（a-win / a-browser / a-cu）→ Windows 手 — live
- **L3 工具**（Dify + 自定义 MCP + 重型 L3）→ 🆕 新 Ubuntu 机 — **待部署**

## 待接入 / 在途

- **新 Ubuntu 入 tailnet → L3 承载**：✅ **tailnet 接入完成**（入网 + ACL 大脑机+Mac→L3:22 + CC agent→L3 SSH 验通[宿主 socat 2223,B 路径] + 防 pivot 实测 + 公网口已删/tailnet-only）；✅ L3 栈：私域 Dify 1.15.0 部署完成（swap 4G 解 RAM，12 容器 healthy）；socat 已 systemd 持久化（socat-l3.service）。⏳ 剩：Dify 模型 provider UI 配 + brain→L3:80 ACL + OC↔Dify 运行时接线。runbook = [`../docs/l3-host-tailnet-onboarding-runbook.md`](../docs/l3-host-tailnet-onboarding-runbook.md)。
- （规划）**DERP 迁独立公网机** → 大脑机公网面归零。
- （规划）**拆 核心 ↔ 北京 socat/sslh 桥**，两区彻底解耦。

> 运维细节（IP / ACL / 端口 / 防火墙目标态）→ [`../docs/core-zone-firewall-baseline.local.md`](../docs/core-zone-firewall-baseline.local.md)（gitignored）。
