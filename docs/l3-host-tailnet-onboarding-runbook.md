---
doc: runbook
title: "新加坡 L3 承载机 — 接入 tailnet runbook(核心私域 · tailnet-only)"
status: current
summary: "接入 tailnet runbook(核心私域 · tailnet-only)"
last_reconciled: "2026-08-27"
---

# 新加坡 L3 承载机 — 接入 tailnet runbook(核心私域 · tailnet-only)

> **状态(2026-06-30):✅ tailnet 接入已完成**(入网 + ACL core-centric + CC agent→L3 SSH 经宿主 socat:2223 验通 + 防 pivot 实测 + 公网口已删=tailnet-only)。**剩 L3 栈部署**(§6,注意 1.9G RAM)。机器 = 新买的新加坡 Ubuntu 云机(腾讯云 SG,2核/1.9G/59G)。
> **OC 角色 = L3 工具承载机**:私域 Dify + 自定义 MCP + 重型 L3 服务,给大脑机分担负载。
> 见 [`../founder-ambient/system.local.md`](../founder-ambient/system.local.md) §机器清单 #5 + [`design/dify-integration.md`](design/dify-integration.md) §4(信任区**双实例**:北京公网 / **本机=核心私域**,deferred 那个就是它)。
> **安全分区**:CORE(私域永不公网)。详细 IP / ACL grant 落 [`core-zone-firewall-baseline.local.md`](core-zone-firewall-baseline.local.md)(gitignored = 攻击地图);**本文 IP-free**。
> **铁律(照 [`core-to-beijing-connectivity-runbook.md`](core-to-beijing-connectivity-runbook.md) 教训)**:① 先加法后减法 —— 每删一个公网口前,对应 tailnet 路径必须已测通;② 落文档防失忆(重启会抹掉没存盘的那层)。
> **本 runbook 只管接入 tailnet**(join + 防火墙 + ACL);**部署 L3 栈**(私域 Dify/自定义 MCP)是 §6 的下一步,另起。

## 0. 前置(创始人手上的事实)
- **机器**:腾讯云 SG,Ubuntu。
- **当前访问**:临时公网 SSH(装完 tailscale、验 tailnet SSH 通后即收掉公网 22)。
- **带外后门**:腾讯云**网页 VNC 控制台** —— 不依赖 SSH/tailscale,任何锁死都能救场。**有它,删公网管理口才安全**(删前确认 VNC 能登)。

## 1. 装 Tailscale + 入网(在新机上跑,经临时公网 SSH)
```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up                 # 浏览器交互登录,加入 founder 的 tailnet(以 member 身份)
tailscale ip -4                   # ← 记下分配到的 100.x.y.z,后面 ACL/文档都要用
```
> 入网身份 = **member**(交互登录)。**默认拒绝**保证它此刻够不到任何东西:当前部署的 ACL 是**显式 IP grant**(非 `autogroup:member`),所以新 member 节点**不会自动**获得大脑管理面 —— 要什么显式加什么。

## 2. ACL:让大脑机能 SSH/部署/调用 L3(管理台 + baseline.local)
**访问模型 = 大脑机驱动**:L3 是服务宿主,**大脑机(`<大脑 IP>`)既 SSH 进去部署、又消费它的 L3 工具**;个人设备里只 Mac 留 break-glass,iPhone 不需要。
最小加法(Phase-1 显式 IP 风格)。**真 IP 一律只写进 `core-zone-firewall-baseline.local.md`(gitignored),本文用符号占位**(防把节点真 IP 提交进 git = 攻击地图):
```jsonc
// grants += (大脑机 → L3:SSH/部署;Mac 留 laptop break-glass;iPhone 不需要)
{ "src": ["<大脑 IP>", "<Mac IP>"], "dst": ["<L3 机 IP>"], "ip": ["tcp:22"] }

// tests += 钉死不变式:L3 机绝不能 SSH 大脑(防 pivot,和 Windows 同款)
//   注意方向:拦的是 L3→大脑(回打);上面 grant 是大脑→L3(出向驱动),反向不冲突。
{ "src": "<L3 机 IP>", "deny": ["<大脑 IP>:22"] }
```
> 真 IP 对照表 + 实际 grant 见 `core-zone-firewall-baseline.local.md` §Tailscale ACL 基线(gitignored)。
- **大脑 → L3 的 L3 工具端口**(Dify web/API、自定义 MCP):**部署阶段(§6)**把大脑那条 grant 拆出来加 `tcp:<端口>`(端口随 Dify/自定义 MCP 定)。这是私域 L3、大脑可调,和北京公网实例 no-straddle 不同。
- **前置(创始人做:需 L3 上的账号权限)**:大脑机 SSH 进 L3 需把**大脑机公钥**加到 L3 `~/.ssh/authorized_keys`(或部署时配);ACL 只开路,真连还要 key。
- **L3 机 → OC App**:**保持默认拒绝**(无 grant)。L3 是服务宿主、不主动访问控制面；真有明确回调需求时，
  只给对应身份窄加 OC App `tcp:8932`，不恢复已退役的 `:8930` 兼容面。

## 3. 验证 tailnet SSH 通(删公网口前必做)
**从大脑机自己验**(它是主 src 且常在线,不必等 Mac):
```bash
# 大脑机 host 上(先把大脑机公钥加到 L3 authorized_keys):
ssh <user>@<L3 机 tailnet IP>     # 走隧道,不受云安全组公网规则影响 → 通
```
> 通了才进 §4。没通别删任何公网口(否则可能把自己锁外面)。
> ⚠️ 别在 CC 沙箱(claude-user)里测——沙箱出网受限会"假 timeout";在大脑机真 host shell 验。

## 4. 锁云安全组(两阶段:先恢复功能,后收紧)
**Phase 1 — 不删任何东西**:确认 tailnet SSH 日常可用、VNC 控制台能登。
**Phase 2 — 收紧(验通后才做)**:
- 删公网 `22` / `80` / `443` / `Ping`(此时 tailnet SSH 已验证)。
- 留 `41641/udp`(可选,助 WireGuard 直连,无攻击面)。
- `ss -tlnp` 对齐规则 ↔ 实际监听(防漂移:规则没有对应监听 = 将来某服务占用即裸奔)。

## 5. 落文档(防失忆 —— 这步别省,core-to-beijing 的血泪)
- **`core-zone-firewall-baseline.local.md`**(gitignored):把"新 MCP 机(待入 tailnet)"那行改成实测态 —— 填真 IP + §2 的 grant + test + Phase-2 已删的公网口。
- **`founder-ambient/system.local.md`**:#5 机的状态从"待入 tailnet"改为"已入 tailnet,角色=L3 承载;L3 栈待部署"。

## 5.5 CC agent → L3 的桥(B 路径)+ socat 持久化(已落地)
CC agent(`claude-user`)在容器里**够不到 tailnet**(沙箱出网受限),故复用 `beijing-idea-factory` 同款:**宿主 socat 把 `172.17.0.1:2223` 转到 L3 tailnet `:22`**(宿主走 tailscale,ACL `大脑→L3:22` 已放行);agent 侧 `~/.ssh/config` 加 `Host l3-host`(HostName 172.17.0.1 / Port 2223 / User ubuntu / 我的 key)。
**持久化 = systemd**(`enable --now`,崩了自愈 + 开机自启,补上北京 socat「未持久化」那条债):
```ini
# /etc/systemd/system/socat-l3.service(宿主)
[Unit]
After=network-online.target tailscaled.service docker.service
Wants=network-online.target
[Service]
ExecStart=/usr/bin/socat TCP-LISTEN:2223,fork,reuseaddr,bind=172.17.0.1 TCP:<L3 机 IP>:22
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
```
> 关键 `After=docker.service`(`bind=172.17.0.1` 需 docker0 先在)+ `tailscaled.service`(够到 L3 tailnet)+ `Restart=always` 自愈。验证 = agent 侧 `ssh l3-host`。真 IP 见 baseline.local。

## 6. 下一步(不在本 runbook):部署 L3 栈
- **私域 Dify + 自定义 MCP + 重型 L3** → 见 [`design/dify-integration.md`](design/dify-integration.md) §4(私域实例)。私域版部署细节可仿 [`dify-deploy-runbook.md`](dify-deploy-runbook.md)(注意:那篇是**北京公网**实例,信任区/no-straddle 假设不同,别照搬安全边界)。
- **大脑注册这些 L3 MCP**:见 §7(统一经 agentgateway,非直接 mcp_servers)。

## 7. ✅ 把 L3 MCP 接进 agentgateway(已端到端验证:Dify canary 2026-07-01)

外部 MCP 统一经 **agentgateway 单入口**暴露(创始人架构主轴,ADR-0044)。完整配方(Dify 为例,实测通:消费方经 gateway 调 → Dify → LKEAP hy3-preview → 混元回答):

1. **Dify 建 app + 发布 MCP**(console API,UI 够不到时):
   - `POST /console/api/apps` `{name, mode:"chat"}` → `app_id`(自动绑已配模型 hy3-preview)
   - `POST /console/api/apps/<app_id>/server` `{description, parameters:{}}` → **`server_code`**
   - MCP 端点 = `http://<L3>:80/mcp/server/<server_code>/mcp`(Streamable HTTP)
   - (Dify console API 认证坑:密码 base64、token 走 cookie、GET 也要 X-CSRF-Token —— 详见项目记忆)
2. **跨机桥**(声明式,★一台机一条、该机全部 MCP 共享):compose 的 `l3-bridge`(`network_mode:host` socat,`172.18.0.1:2280 → L3:80`);L3 真 IP 走 gitignored `.env` 的 `L3_HOST_IP`。
3. **登记**:`team/core/resources.yaml` 加(`kind: mcp`/`transport: http`/非 `substrate`/endpoint 经桥 `http://172.18.0.1:2280/mcp/server/<code>/mcp`)。
4. **绑**:`team/core/roster.yaml` 给消费 role `bind: - {mcp: <name>}`。
5. **重生成 + 重启**:`tools/architecture/generate_gateway_config.py --out substrate/tool_access/gateway/config.yaml` → 重建 agentgateway(★**从 master compose**,防 worktree 漂移,见 [`../substrate/tool_access/gateway/README.md`](../substrate/tool_access/gateway/README.md) 部署纪律)。
6. **验证**:消费方连 `http://oc-agentgateway:3000/<profile>/mcp`(容器内)或 `127.0.0.1:8955/<profile>/mcp`(host)→ initialize + tools/list 看到工具 → tools/call 得回答。

> ⚠️ `config.yaml` 是生成物(ADR-0047),**别手改**。稳态成本:加一个 MCP = `resources.yaml` +1 行;接一台新机 = 一次性一条桥。真 IP/server_code 处置见项目安全纪律。
