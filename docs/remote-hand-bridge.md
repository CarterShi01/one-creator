# 远程「手」桥 — 大脑驱动一台远程机器(计划 · ⏸️ 已推迟)

> **状态:已推迟,现在不做。** 未来在一台**专用 Windows VPS**(隔离的安全环境)上做,**不在个人 Mac 上做**。
> 本文 = 未来执行的完整记录:想做什么、为什么换环境、架构、已勘明的坑、可直接用的 prompt、落地清单。
> 配套细节:[`bridge-setup-vps.md`](bridge-setup-vps.md)(大脑这端的注册机制/草稿/晨间步,大脑端不变)。

---

## 0. 想做什么
让 one-creator(VPS 大脑)驱动一台**远程机器**去:① 操作带**登录态**的浏览器(调试)② 截图 ③ 跑 **Codex** / 操作本地 app。原则:**手跑在资源所在处**。

## 1. 关键决策:用专用 Windows VPS,不用个人 Mac(= 为什么推迟)
- 远程大脑驱动**登录态浏览器** = 能"以你身份"在已登录站点动手,**爆炸半径极大**。
- 放**个人 Mac** = 风险压在你主力机 + 你全部真实登录上。
- 改放**专用、可丢弃、隔离的 Windows VPS**:只在那台机登录"需要被自动化"的少数站点;被攻陷,半径限于那台 VPS,不波及个人机。**更安全 → 故推迟到买了这台再做。**

## 2. 架构(已定,别重新推导)
- **传输**:Tailscale 私网(NAT 穿透 + 加密 + 私有,**不对公网暴露**)。
- **远程机(未来 Windows VPS)跑两个 HTTP MCP**(只绑 tailnet):
  - **browser-MCP**(playwright,接管带登录态的浏览器,CDP `--remote-debugging-port`)— 精确调试。
  - **Codex-as-MCP**(通用手:跑命令/截图/操作 app/写代码;`codex mcp-server` 是 stdio → 用 **mcp-proxy** 暴露成 HTTP)。
- **大脑侧注册**:`hermes-home/claude-code/.claude.json` 的 `mcpServers`(`type: http`),或 `claude mcp add --transport http --scope user <name> <url>`。
- **取舍**:Codex-as-MCP(委托式,省微操、**费 token**、可见性低)vs 直接 browser/shell MCP(精确、省 token、话多)→ **hybrid**:Codex 当总手,browser-MCP 当精确调试。

## 3. 已勘明的坑(实读/实测,别再踩)
1. **容器够不到宿主 tailnet**:大脑的「手」跑在 docker 容器(网桥),远程机在宿主 tailnet(100.x);容器发往 100.x 的包源地址是 172.x、**无法回程** → 必须**宿主中转**:`socat` 转发 + compose 给 agent/webui 加 `extra_hosts: ["host.docker.internal:host-gateway"]`,注册 URL 走 `http://host.docker.internal:<port>`。
2. **Host 头白名单 403**:远程 MCP 的 `--allowed-hosts` **必须含容器实际发的 Host**(如 `host.docker.internal:8930/8931`),否则一律 403(已用现有 playwright-mcp 实测印证)。
3. **Codex MCP 是 stdio** → 跨机要 mcp-proxy(stdio→HTTP);playwright-mcp 原生 HTTP 不用代理。
4. **socat 当时 VPS 未装**(需 sudo `apt-get install socat`);`ip_forward=1` 已开。
5. **安全**:`approvals.mode: manual`;Tailscale ACL 限**只大脑 VPS 够到**远程机;登录态浏览器**逐动作人工确认**;**绝不无人值守跑这条**。

## 4. Windows 特定差异(未来执行时,相对 Mac 方案的改动)
- **Codex**:确认 Codex CLI 的 Windows 支持(可能走 WSL2);`codex mcp-server` 同理。
- **浏览器**:playwright-mcp 跨平台 OK;Windows 的 Chrome/Edge 用 `--remote-debugging-port` + 独立 user-data-dir 起,接 CDP。
- **截图/操作 app**:Windows 没有 `screencapture`;用 Codex 的 PowerShell + Windows 截图(或 computer-use MCP)。
- **Tailscale**:装 Windows 客户端。
- **包管理**:没有 brew;用 winget / scoop / 直接安装。
- **角色定位**:这台 Windows VPS 是**手的环境**;**大脑仍在原 Linux VPS(docker)**,§3.1/§3.2 的坑在大脑这端不变。

## 5. 可直接用的 prompt(未来贴给两端;把"Mac"换成"Windows VPS")

**贴给远程机(Windows VPS)的 Codex**(备环境,不授权/不登录/不暴露公网):
```
为"大脑 ↔ 远程手"的桥准备【本机这一端】:Codex 当通用手 + browser-MCP 当精确调试。
今晚把不需我授权/登录的做了,留晨间清单。
A) Codex-as-MCP:codex mcp-server(stdio)用验证过的 stdio→HTTP/SSE mcp-proxy 暴露成 HTTP,绑 <TAILNET_IP>:8930,
   --allowed-hosts 含 host.docker.internal:8930(大脑容器会用这个 Host)。
B) browser-MCP:Chrome/Edge --remote-debugging-port=9222 --user-data-dir=...automation;
   playwright-mcp --cdp-endpoint http://127.0.0.1:9222 --host <TAILNET_IP> --port 8931
   --allowed-hosts host.docker.internal:8931。
做:装 node/Codex/Tailscale(不 tailscale up)/proxy(验证可用);写启动脚本(IP 占位符);干跑自测(--help、调试端口、截图、codex 小任务);写 SETUP.md(晨间:tailscale up、取 IP、填脚本、登录站点、起两端点)。
硬停:不 tailscale up/不登录/不绑公网/不常驻/不可逆。
```

**贴给大脑 VPS 的 Claude Code**:见 [`bridge-setup-vps.md`](bridge-setup-vps.md)(注册机制、两条草稿、晨间清单——大脑端不变,远程端从 Mac 换成 Windows VPS)。

## 6. 恢复时从这里开始
1. 买 Windows VPS;两端装 Tailscale、`tailscale up`、取远程机 tailnet IP、设 ACL(只放行大脑 VPS)。
2. 按 §2 架构 + §3 避坑 + §4 Windows 差异落地远程端两个 MCP(只绑 tailnet、设 `--allowed-hosts`)。
3. 大脑端:加 `extra_hosts` + 起 socat 中转 + 在 `.claude.json` 加两条注册 + `up -d` 重建。
4. 验证:`claude mcp list` 见两条;经 Codex 截图;经 browser-MCP 截一张登录站点图。全程 manual approval。

---

## 为什么记这篇(免得未来重做功课)
架构、Codex-as-MCP 的成本取舍、两个会咬人的坑(容器→tailnet、Host-403)、Codex stdio 需代理、安全姿势——都已实读/实测过。未来买了 Windows VPS 直接照此执行,不用重新调研。
