---
doc: runbook
title: "Windows VPS 构建 runbook — 让大脑/CC 从 4 层控制这台机(传输=Tailscale B)"
status: current
summary: "让大脑/CC 从 4 层控制这台机(传输=Tailscale B)"
last_reconciled: "2026-07-03"
---

# Windows VPS 构建 runbook — 让大脑/CC 从 4 层控制这台机(传输=Tailscale B)

> **状态:🎉 单 persona 桥端到端打通(2026-06-10)。P1–P6 连通性全过:`claude mcp list` 中 `a-browser`/`a-win`/`a-cu` 全 ✓ Connected,收紧态(ACL 锁死 + 防火墙限源 + socat 绑私网)。剩:功能验证(截 GitHub 图)+ 常驻化(✅ 宿主 socat 已转 compose sidecar;待 Windows MCP→登录启动项)+ 克隆 persona-b。** 本文 = 把 [`remote-hand-bridge.md`](remote-hand-bridge.md) §7/§8 蓝图落成**可执行 runbook**:Codex 当建造工,逐层装 MCP;大脑/CC 经私网远程驱动。
> **传输已定 = B · Tailscale**(命脉机选最高安全:**零公网面 + 端到端 WireGuard 加密 + 第三方看不到流量**;详见决策 §5)。⚠️ 原 Cloudflare A 方案因 `enjoyapier.cloud` 的 DNS 在 **DNSPod(腾讯云)非 Cloudflare** 走不通,且公网面/第三方终止 TLS 对命脉机不利,故弃用。
> 配套:[`bridge-setup-vps.md`](bridge-setup-vps.md)(**Tailscale 容器→tailnet 接线机制,本文大量引用**)· [`remote-hand-bridge.md`](remote-hand-bridge.md)(蓝图/四层/坑)· [`hitl-governance.md`](hitl-governance.md)(L6 七类硬门)。

---

## 0. 角色与边界(先读,否则会拧巴)

- **Codex(已装在 Windows 上)= 建造工**:装软件、写启动脚本、本地自测(127.0.0.1)。建完即收工,**不是长期控制这台机的"手"**。
- **长期那只"手" = 这 4 层各自的 MCP 端点**,由**大脑/CC 经 Tailscale 私网远程驱动**。
- **Codex 能做 🤖**:装/配/写脚本/本地自测(含装 Tailscale 客户端,但不 `up`)。
- **只有你能做 🧍**(硬边界,Codex 不许碰):
  - 任何 app 的**扫码/登录**(登录态 = 皇冠明珠)
  - **`tailscale up` 授权**(两端:Windows + Ubuntu 宿主,弹浏览器登你的 tailnet)、配 **ACL**(只放行大脑节点)
  - **Ubuntu 宿主装/起 socat 中转 + 改 compose**(需 sudo)
  - 命中 L6 七类硬门的**逐动作审批**

---

## 0.5 协作模式(本文按 [`cc-codex-collab-standard.md`](cc-codex-collab-standard.md) 分角色)

本 runbook 两段 prompt **物理分开、各自整段贴给对应 agent**:
- **A 段 = CC(Ubuntu)侧** = 设计 + 写本文档 + 大脑端注册 + commit/push(见下 §A,落地分散在 §6 大脑注册)。
- **B 段 = Codex(Windows)侧** = 可直接贴 Codex 的执行指令(见 §8;先 §8.0 `git pull` 取最新本文档)。
- C 段硬边界 = §0/§7;D 段验证回报 = §9。

### §A · 给 CC(Ubuntu/one-creator)侧的 prompt
```
你是 one-creator 的设计与 repo 权威(Ubuntu 主控机)。就这台 Windows 桥:
1. 维护本 runbook 为唯一契约;任何设计变更只改这里 + push master,不口头交接。
2. 不远程登录 Windows、不替 Codex 跑 Windows 命令——你只出 spec。
3. Codex/你把 Windows 侧产物(SETUP.md/状态)回报上来后,把里程碑记进本文档。
4. 待 Codex 建好 + 你两端 `tailscale up` + 起 socat:在 hermes-home/claude-code/.claude.json
   注册 a-* 端点(§6,url=http://host.docker.internal:<port>/mcp,Tailscale 私网=鉴权,无 token)。
5. 全程 approvals.mode=manual;对外/花钱/改凭证走 L6 硬门。
```

---

## 1. Phase 0 · 前置

**🤖 Codex 做:**
- 装 Git、Chrome(或 Edge)。Node 已有(Codex 用的)。
- 建工作目录 `C:\bridge\`(放脚本、user-data-dir、tailscale 配置)。
- **防火墙:默认拒绝所有入站**。传输只走 **Tailscale(WireGuard 出站 mesh)**;MCP **绑 Tailscale 接口 IP**(只在 tailnet 可见,不在公网/LAN/loopback 之外暴露),**绝不绑 0.0.0.0/公网**。
- **建标准(非管理员)用户 `cartershi`**(= **前期唯一**的工作/persona 用户;§11 多-persona 是未来扩展,现在不建第二个):Administrator **只用于装机/装机器级服务**;runtime(Chrome user-data-dir、各层 MCP)**全部在 `cartershi` 的登录会话里跑**,不放 Administrator 名下(会话隔离坑见 §11.1)。
  > 命名约定:`a-` = **逻辑端口槽位**(persona 槽 a 当前绑用户 `cartershi`;第二用户走槽 `b-`)。Tailscale 下不再有子域,`a-browser`/`a-win`/`a-cu` 只是 `.claude.json` 里的 **mcp 逻辑名**,实际靠**端口** 8931/8951/8971 区分。

**🧍 只有你:**
- **保活桌面会话**:RDP 一断 Windows 就锁屏 → 层②③(GUI/computer-use)立刻瞎。配自动登录 + 不锁屏,或保持一个 console 会话。**这是 ②③ 能用的前提。**

---

## 2. 层① · 持久浏览器 + playwright-MCP(最值钱)

**🤖 Codex 做:**
- 固定 **user-data-dir** 启动 Chrome,带 CDP 调试口:
  ```
  chrome.exe --remote-debugging-port=9222 --user-data-dir=C:\bridge\chrome-automation
  ```
- 装并起 playwright-MCP 连 CDP。**绑 Tailscale 接口 IP**(`tailscale up` 后用 `tailscale ip -4` 拿,记为 `<WIN_TS_IP>`;P1 没 up 时先用占位/127.0.0.1 自测,P4 up 后改绑):
  ```
  npx @playwright/mcp@latest --cdp-endpoint http://127.0.0.1:9222 --host <WIN_TS_IP> --port 8931 --allowed-hosts host.docker.internal:8931,<WIN_TS_IP>:8931
  ```
  > ⚠️ `--allowed-hosts` **必须含 `host.docker.internal:8931`** —— 因为大脑容器经 Ubuntu 宿主 socat 转发过来时,Host 头是 `host.docker.internal:8931`(socat 裸 TCP 透传,`bridge-setup-vps.md` §②.5 实测)。否则一律 403。`<WIN_TS_IP>:8931` 是给本机自测用。
- 写成 `C:\bridge\start-browser.ps1`;自测:截一张 `about:blank` 图。

**🧍 只有你:** 在那个 Chrome 里**扫码/登录**你要自动化的网站(登录态存进 `chrome-automation`,以后手带着登录态操作)。

---

## 3. 层② · Windows-MCP(UIA,操作原生 app)— 包已选定(CC 预研 2026-06)

**选定:[`CursorTouch/Windows-MCP`](https://github.com/CursorTouch/Windows-MCP)**(UIAutomation,按控件名而非坐标点;Win7–11;社区最主流,与本桥设计同名)。备选:[`shanselman/FlaUI-MCP`](https://github.com/shanselman/FlaUI-MCP)、[`sbroenne/mcp-windows`](https://github.com/sbroenne/mcp-windows)。

**🤖 已落地(P3.5 实测,windows-mcp 0.8.2):**
- **原生 Streamable HTTP**(`windows-mcp serve --transport streamable-http --host $tsip --port 8951 --stateless-http`)——**不需要 stdio 代理**。`$tsip = tailscale ip -4`,绑 Tailscale 接口 IP。
- ⚠️ **Host 校验取舍(已决)**:windows-mcp **有 Host 校验、但 CLI 不暴露 allowed-hosts**。默认 `Host: host.docker.internal:8951` → `400 Invalid host header`;加 **`--allow-insecure-remote`** 后 → `405`(Host 已通过)。→ **采用 `--allow-insecure-remote`,安全边界由"只绑 tailnet IP + tailnet ACL 限大脑节点"承担**(Host 头本非真鉴权,网络层才是)。⚠️ **前提:ACL 必须严格只放行大脑节点**,否则任意 tailnet 节点可达。
- 自测:tools/list 返回 Snapshot/Screenshot/Click/Type 等;Snapshot 拿到窗口与 UI Tree。✓

---

## 4. 层③ · computer-use 视觉兜底(终极)— 包已选定 + 排雷

**选定:[`Open Computer Use`](https://www.npmjs.com/package/open-computer-use)**(npm `open-computer-use`,MCP 暴露 截图/点击/输入,跨 mac/linux/**Windows**,任意 model 可接)。
> 🚫 **排雷**:**不要**选 `Yambr`/`Wide-Moat` 那个同名 **open-computer-use**(它是"给 LLM 一个 Docker 沙箱电脑",够不到你的 Windows 主机 → 选错是死路)。

**🤖 已落地(P3.5 实测,open-computer-use 0.1.52):**
- 是 **stdio MCP**,用 **mcp-proxy 包成 HTTP**:`mcp-proxy --host $tsip --port 8971 --server stream --streamEndpoint /mcp --shell -- npx.cmd -y open-computer-use mcp`。(supergateway 试过,无 host 绑定项,弃用。)
- **Host:** mcp-proxy 无 allowlist,`host.docker.internal:8971` 直接放行 → `400 No sessionId`(已打到 MCP route)✓。
- 自测:list_apps 返回 Notepad/Chrome 等;get_app_state(notepad) 返回无障碍树 + 截图。✓ 仅给 ①② 拿不到的 app 用,**默认不启**。

---

## 5. 传输 · B · Tailscale(= P4)

> **为何选 B(命脉机决策)**:Tailscale = **零公网面**(端点只在你私有 tailnet,公网解析/够不到)+ **端到端 WireGuard 加密**(Tailscale 自己看不到明文)+ **凭证泄漏要先成为 tailnet 节点**(可见可吊销)。比 Cloudflare(留公网可达端点 + 第三方终止 TLS)更适合"握全部登录态"的机。代价仅是大脑容器→tailnet 需 socat 中转(下文,非安全弱点)。
> 拓扑:Windows MCP 绑 `<WIN_TS_IP>:port`(只在 tailnet)→ Ubuntu 宿主(同 tailnet)socat 把 `宿主:port` 转发到 `<WIN_TS_IP>:port` → 大脑容器经 `host.docker.internal:port` 够到宿主。详见 [`bridge-setup-vps.md`](bridge-setup-vps.md) §②/§③。

**🤖 Codex 做(P3:只装客户端,不 up):**
- 装 Tailscale for Windows(`winget install Tailscale.Tailscale` 或官方 MSI)。**不 `tailscale up`**(授权=你)。
- (cloudflared 之前 P1 装的现在用不上,留着无害,或卸掉。)

**🧍 只有你(P4):**

*Windows 侧:*
```powershell
tailscale up                  # 弹浏览器,登你的 tailnet
tailscale ip -4               # 记下 <WIN_TS_IP>(100.x);填回各 start-*.ps1 的 --host 与 allowed-hosts
```
- 把各层 MCP 的 `--host` 改绑 `<WIN_TS_IP>`、allowed-hosts 含 `host.docker.internal:<port>`(§2/§3)。重跑 start 脚本。
- Windows 防火墙:入站 8931/8951/8971 **仅允许 Tailscale 接口**(其余拒绝)。

*Ubuntu 宿主侧(需 sudo;`bridge-setup-vps.md` §②.A/④):*
```bash
curl -fsSL https://tailscale.com/install.sh | sh && sudo tailscale up   # 同一 tailnet
sudo apt-get install -y socat
# 把宿主端口转发到 Windows 的 tailnet IP(先验 8931,层②③ 起来再加 8951/8971):
socat TCP-LISTEN:8931,fork,reuseaddr TCP:<WIN_TS_IP>:8931 &
```
- **Tailscale ACL**:只放行**大脑节点(Ubuntu 宿主)**够到 Windows 的 8931/8951/8971,别的节点一律拒。

> **产出给 CC(P5 用)**:把 **`<WIN_TS_IP>`** 告诉我(这不是 secret,可直接说);我配 compose 的 `extra_hosts` + 注册 mcp 条目(§6)。socat 可先手动验证,通了再转 **compose sidecar 常驻**(`bridge-socat-*`,见「最终工作态」;不用 systemd)。

---

## 6. 大脑端注册(在大脑那台机,不在 Windows;CC 做)— Tailscale,无 token

**机制(Tailscale 下无 secret 要存——私网即鉴权):**
- 大脑(CC)跑在 hermes-agent **容器**(docker 网桥),Windows MCP 在 **tailnet**(`<WIN_TS_IP>`)。容器默认**够不到宿主 tailnet** → 经 **Ubuntu 宿主 socat 中转**(§5)+ 容器用 `host.docker.internal` 够到宿主(`bridge-setup-vps.md` §②.A)。
- 因此 mcp 的 url 指 **`http://host.docker.internal:<port>/mcp`**,**不带任何 header/token**(tailnet 成员 + ACL = 鉴权)。

**① compose 给 hermes-agent(+webui)加 host-gateway:**
```yaml
extra_hosts:
  - "host.docker.internal:host-gateway"
```

**② ★必须双注册(实测教训,2026-06-10)** —— MCP 有**两套独立注册表**,只注册一处会让 webui 大脑用错 MCP:
- **`hermes-home/config.yaml` 的 `mcp_servers`** ← **webui/大脑 agent(tc-code 等,用 Hermes `mcp` toolset)读这里**。
- **`hermes-home/claude-code/.claude.json` 的 `mcpServers`** ← **CC 手(claude-code skill 子进程)读这里**。
- 🩸 只加 `.claude.json` → `claude mcp list` 看着通,但 **webui 大脑 agent 找不到 a-browser,会 fallback 用本地 `playwright`(干净无登录浏览器)→ 截出来是未登录页**。两处都加才对。

`config.yaml`(大脑侧):
```yaml
mcp_servers:
  a-browser: { url: http://host.docker.internal:8931/mcp }
  a-win:     { url: http://host.docker.internal:8951/mcp }
  a-cu:      { url: http://host.docker.internal:8971/mcp }
```
`.claude.json`(CC 侧):`"a-browser": { "type": "http", "url": "http://host.docker.internal:8931/mcp" }`(a-win/a-cu 同理)。
- 改 `config.yaml` 后需 **`docker compose restart hermes-agent hermes-webui`** 才生效。
- ⚠️ **本地 `playwright`(`oc-playwright-mcp`)和 `a-browser` 都是浏览器 MCP、易混**:给大脑下任务要**点名 a-browser**(它连 Windows 登录态浏览器),否则可能抓到本地 playwright。
- (`a-win`=8951 / `a-cu`=8971;persona-b 用 8932/8952/8972 + 各自 socat。`a-*` 靠端口区分。)

**③ Host 头白名单**:容器发出的 Host = `host.docker.internal:8931`(socat 裸 TCP 透传)→ Windows 侧各 MCP 的 `--allowed-hosts` **必须含 `host.docker.internal:<port>`**(`bridge-setup-vps.md` §②.5 实测,否则 403)。

> ⏳ **时序**:P4 你两端 `tailscale up` + 起 socat + 给我 `<WIN_TS_IP>` → CC 加 compose `extra_hosts` + 把 §6② mcp 条目加进 `.claude.json` → `docker compose up -d` → P6 验证。**在此之前不加 mcp 条目**,免得 CC 连不存在端点报错。

---

## 7. 🛑 给 Codex 的硬停(必须写进 brief)

装可以,**但不许**:扫码登录任何 app · `tailscale up`(授权=你)· 把任何端口绑 `0.0.0.0`/LAN/公网 · 常驻无人值守 · 任何不可逆动作。**这些全留给你手动。**

---

## 8. 可直接贴给 Codex 的 brief(= B 段)

> 在 Windows 上把这段贴进 Codex(审批开 ask-for-approval)。
> **§8.0 先同步**:Codex 干活前先 `git pull` 取最新本文档(首次接入见 [`cc-codex-collab-standard.md`](cc-codex-collab-standard.md) §2:装 git → 只读 deploy key → sparse-checkout `docs/`)。本文档是唯一契约,以拉到的最新版为准。

```
你是这台 Windows VPS(Windows Server 2022)的建造工。目标:装好让远程"手"经 MCP 控制本机的 3 层,传输走 Tailscale。MCP 监听绑 Tailscale 接口 IP(只在 tailnet 可见),绝不绑 0.0.0.0/公网。逐步提议命令、等我确认再执行。

[P1 已完成:用户 cartershi、Chrome+playwright-mcp(8931)、start-browser.ps1、SETUP.md 都在。本轮做 P3 的层②③ + 装 Tailscale 客户端。]

工作目录 C:\bridge\。<WIN_TS_IP> = 你 tailscale up 后的 100.x(P4 才有;现在用占位)。

② 原生 app 层:装 CursorTouch/Windows-MCP(github.com/CursorTouch/Windows-MCP,UIAutomation);写 start-winmcp.ps1;自测枚举某 app 的 UI 元素树。⚠️ 先确认 stdio 还是 HTTP:socat 转发的是 HTTP,所以要是个 HTTP 监听 → stdio-only 就用 mcp-proxy/supergateway 包成 HTTP,监听 <WIN_TS_IP>:8951,allowed-hosts 含 host.docker.internal:8951。

③ 视觉兜底:装 Open Computer Use(producthunt 那个 npm 可装、跨平台含 Windows 的;❌不要 Yambr/Wide-Moat 那个 Docker 沙箱同名货),HTTP 监听 <WIN_TS_IP>:8971,allowed-hosts 含 host.docker.internal:8971;写 start-cu.ps1。默认不启。

④ 传输:装 Tailscale for Windows 客户端(winget install Tailscale.Tailscale 或官方 MSI)。【不 tailscale up】(授权=我)。

最后更新 C:\bridge\SETUP.md:每层脚本/端口/transport(stdio 还是 HTTP、是否包了代理)、以及【留给我手动】清单(tailscale up、改 --host 绑 <WIN_TS_IP>、防火墙限 Tailscale 接口)。

硬停(绝不做):不扫码/登录任何 app;不 tailscale up;不把端口绑 0.0.0.0/LAN/公网;不常驻无人值守;不做任何不可逆动作。这些我手动。
```

### 8.1 执行顺序(逐 phase + 验证门,别一口气全做)

> **关键拆分**:Codex 以 **admin** 跑 = **装软件 + 写脚本 + 在自己会话自测二进制可用**;**真正 runtime 在 cartershi 会话**里跑(由你登 cartershi 启动脚本)——因为别的会话进程够不到 cartershi 桌面。装机级东西(Chrome、Tailscale 客户端、建用户)admin 做;`tailscale up` 是**机器级**(admin 跑即可);**跑 Chrome/MCP 在 cartershi 会话**(桌面相关才分会话,Tailscale/网络不分)。

| Phase | 谁 | 做什么 | 验证门(过了才下一 phase)|
|---|---|---|---|
| **P1** | 🤖 Codex(admin) | 建标准用户 `cartershi`;机器级装 Chrome;写 `C:\bridge\start-browser.ps1`(CDP 9222 + playwright-mcp 8931);**admin 会话自测** playwright-mcp 能起、能截图;装 cloudflared(不 login/不 run) | admin 下 `curl http://127.0.0.1:8931/mcp` 非拒绝;截图成功 |
| **P2** | 🧍 你 | **登录 cartershi 会话**(RDP/切换用户)→ 跑 `start-browser.ps1` → 在那个 Chrome **扫码登录**你要自动化的站点 | cartershi 会话里 8931 活、站点已登录 |
| **P3** | 🤖 Codex | 层② Windows-MCP(查最新 repo 装)+ 写 `start-winmcp.ps1`;层③ Open Computer Use(可延后) | 枚举某 app UI 元素树成功 |
| **P4** | 🧍 你 | Tailscale 上线(§5):两端 `tailscale up` + ACL;Windows MCP 改绑 `<WIN_TS_IP>` + 防火墙限 Tailscale 接口;Ubuntu 宿主装 socat + 转发 8931→`<WIN_TS_IP>:8931`;把 `<WIN_TS_IP>` 给我 | Ubuntu 宿主 `curl <WIN_TS_IP>:8931` 非拒绝 |
| **P5** | 🤖 CC(我,Ubuntu) | compose 加 `extra_hosts` + 注册 `a-*` 端点(§6,url=host.docker.internal:port,无 token)+ `up -d` | `claude mcp list` 见 `a-browser` |
| **P6** | 🧍+🤖 | 验证:大脑经 `a-browser` 截一张 **GitHub 已登录页**图(§9),全程 manual | 截图成功 = 单 persona 通 |
| **后续** | — | 克隆 persona-b(§11.5)= multi-user | — |

> 每个 🧍/🤖 phase 完成后,你把结果(成功/报错/SETUP.md 关键行)**转述给 CC**(协作标准 §1 回报),我据此决定下一步或修 spec。

---

## 9. 验证(建完后)

> ✅ **2026-06-10 实测:`a-browser`/`a-win`/`a-cu` 在容器内 `claude mcp list` 全部 ✓ Connected —— 单 persona 桥端到端打通,且在收紧态下(见下"最终工作态")。**

### ⚠️ 头号排错坑(白白耗了一整轮):别在 `claude-user` 下测网络
- **`claude-user` 是 Claude Code 的沙箱用户,出网被限(非白名单 IP 直接 DROP → curl 全程 timeout)。** 之前所有"防火墙/ACL/WFP"假象都是它造成的。
- **正确测法:用 `root`(`sudo`)或在容器内测**(`sudo docker compose exec hermes-agent curl ...`)。root curl 到 `100.111.25.20:8931` 返回 400 那一刻,就证明整条 Windows 路其实一直是好的。
- **真实大脑链路不受影响**:socat 走 root、容器是独立进程,都不在 claude-user 沙箱里。

### 最终工作态(收紧 + 实测值)
- **GW(host.docker.internal 解析)= `172.17.0.1`**;socat 三条 `bind=172.17.0.1`(私有、非公网)转发到 `100.111.25.20:8931/8951/8971`。
- **Tailscale ACL 收紧**:`{src:[100.80.85.62], dst:[100.111.25.20], ip:[tcp:8931,tcp:8951,tcp:8971]}`(单一用途,其余全拒)。
- **Windows 防火墙**:ON + 规则按 Tailscale 网卡 + `RemoteAddress 100.80.85.62`。
- **`.claude.json`**:`a-browser`/`a-win`/`a-cu` = `http://host.docker.internal:8931|8951|8971/mcp`,无 token。
- ✅ **宿主 socat 已常驻(2026-06-10)**:不再手动 `socat &`,改为 **docker-compose sidecar**(`bridge-socat-browser`/`-win`/`-cu`,`network_mode: host` + `restart: unless-stopped`,`bind=172.17.0.1` 转发到 `100.111.25.20:8931/8951/8971`)。Docker 当 supervisor + 开机自启,无需 systemd/cron;容器不在 claude-user 沙箱故出网正常。起:`docker compose up -d bridge-socat-browser bridge-socat-win bridge-socat-cu`。
  - **为何不用 cron**:`claude-user` cron 受沙箱限出网,socat 外连 100.x 会被 DROP(= runbook 头号坑);要能跑得用 root cron,而那已需 root 且对长驻+排序+自拉转发不如 systemd/Docker。sidecar 无需 root、Docker 已在跑 = 最省。
- ⏳ **仍未常驻(待办)= Windows 半边**:三 MCP 仍在 cartershi 会话前台跑 → 登出/重启即失效。需 Windows MCP→cartershi 登录启动项 + 会话保活(关锁屏)。这半边在 Windows 上做(Codex),CC 这台够不到。

### 验证步骤
1. Windows 本机:`curl http://<WIN_TS_IP>:8931/mcp`。**判读**:`403`(Host 不在白名单)= 服务活 + 白名单生效;`400`(Host 在白名单但 curl 非合法 MCP 握手)= 已穿过白名单、打到了 MCP = 活;**只有 `connection refused` 才是死**。(P1 实测:127.0.0.1→403、localhost→400,均为健康。)
2. Ubuntu 宿主(同 tailnet):`curl -sI http://<WIN_TS_IP>:8931/mcp` 非拒绝;再 `docker compose exec hermes-agent curl -sI http://host.docker.internal:8931/mcp`(经 socat)非拒绝。
3. `claude mcp list` 见 `a-browser` 等;让手经 `a-browser` 截一张 **GitHub 已登录页**(右上角头像可见)的图 = 层① 端到端通。全程 `approvals.mode: manual`。
   - **首个练手目标 = GitHub(层① web)+ Windows 自带 app 如记事本/计算器(层②③ computer-use 冒烟,无需账号)。**
   - ⚠️ **国内飞书/微信/小红书等国内服务不在这台新加坡机 GUI**:web 从境外 IP 会被重定向到国际版(账号不通),GUI 是逆地理的死路 → **走各自官方 API/MCP**(飞书已接 `lark-mcp-hand-wired`,节点无关)。GUI/computer-use 这台机只接国际可达的目标。

### 9.1 操作提示:验登录 vs 展示截图(2026-06-10 实测教训)
- **验状态(登录/页面内容)→ 用 `browser_snapshot`**(无障碍树,文本内联返回):便宜、可靠、不碰图片文件。**别用截图验状态。**
- **要在 webui 里展示网页截图 → 调 a-browser `browser_take_screenshot` 但【不传 filename】**,让它**内联返回图片字节**(base64)→ 大脑落 image_cache → `MEDIA:` 显示。
  - 🩸 **坑**:传了 filename,playwright 会把图**存到 Windows 文件系统**,Linux 大脑容器**读不到、展示不了**。
  - 🩸 **别用 a-win/a-cu 截浏览器**:那是操作原生 app 的(截的是**整个桌面 + UIA 标注框 + 别的窗口**,又丑又要先对焦);层① 网页归 a-browser、层②③ 原生 app 归 a-win/a-cu,**别混用**。

---

## 10. 层0(官方通道/API)单独走,大多不在这台机

飞书已接(MCP)。微信 **ClawBot/QClaw 能否给 Hermes+CC 复用 = 待核实**(`remote-hand-bridge.md` §3.1)。Notion/公众号/企业微信走各自 API。这些**节点无关、不封号、不需要这台 Windows 机**,先接掉能省一大半 GUI 活。

---

## 11. 多 persona(多 Windows 用户)扩展 — Server 2022 已确认支持并发

> 🔭 **现状:前期只 `cartershi` 一个用户(槽 a)。本节是未来扩展蓝图,现在不建第二个用户**;等单用户 §1–9 全通了再按 §11.5 克隆。

机器实测 = **Windows Server 2022 Datacenter** → 原生支持并发多会话,**2 个 persona 可同时各有活桌面**跑 GUI 自动化(开箱 2 会话管理额度)。要 **3+ 并发** persona → 装 **RDS Session Host 角色 + CAL**(120 天宽限期)。这就是你"2 个用户各自一套 app/媒体软件、被 Hermes/CC 分别控制"的落地形态。

### 11.1 模型:1 persona = 1 Windows 标准用户(= OS 层的 WorkMode)
和大脑 profile 按身份隔离同构:每个 Windows 用户 = 一个 persona 的隔离边界,各装/各登录自己的账号。
- Administrator **只用于搭建/装机**;persona 一律**标准(非管理员)用户** → 被攻陷半径限在该账户,炸不掉整机。
- app **机器级装一次**,各 persona 登录**自己的账号** → 登录态按各自 `%APPDATA%` 存,互不串(不用为每 persona 重装)。
- ⚠️ **关键 Windows 坑:MCP 必须跑在目标 persona 的交互会话内**。以 SYSTEM/服务身份跑的进程**够不到别人的桌面**(会话隔离 + UIPI)→ 层②③ 直接失效。所以每 persona 的 playwright / Windows-MCP / CU **要在该用户登录的会话里启动**(放该用户启动项 / 该会话内计划任务),**不能用一个全局服务统管**。
- **Tailscale 例外**:Tailscale 客户端是**机器级单守护**(一个就够,所有 persona 共用同一 tailnet 节点),不碰桌面;各 persona 的区分在**端口**(MCP 绑 `<WIN_TS_IP>:不同端口`)。socat 在 Ubuntu 宿主每端口一条。

### 11.2 端口 + 子域规划(2 persona 示例)

| 用户(槽) | Chrome CDP | playwright-MCP | Windows-MCP | CU 兜底 | mcp 逻辑名(socat 宿主端口) |
|---|---|---|---|---|---|
| **cartershi(槽 a,现役)** | 9222 | 8931 | 8951 | 8971 | `a-browser`/`a-win`/`a-cu`(宿主转发 8931/8951/8971) |
| 第二用户(槽 b,未来) | 9322 | 8932 | 8952 | 8972 | `b-browser`/`b-win`/`b-cu`(宿主转发 8932/8952/8972) |

Tailscale 下**无子域**:同一 Windows tailnet 主机上**按端口区分**各 persona/各层;Ubuntu 宿主每端口一条 socat 转发到 `<WIN_TS_IP>:port`,大脑容器经 `host.docker.internal:port` 够到。每层 MCP 的 `--allowed-hosts` 含 `host.docker.internal:port`。

### 11.3 大脑侧:1 persona = 1 profile
profile `cartershi` 只注册 `a-*` 端点;`persona-b` 注册 `b-*`。**联邦,互不串**——与 hermes 多 profile 隔离同构。

### 11.4 桌面保活(每 persona 会话)
每 persona 会话要**保持活、不锁屏**(关屏保 / 关锁屏超时;断开 RDP 后会话留为活动)。否则层②③ 在你没盯着时会瞎。你(admin)同时连着看 = 第 3 会话、超默认 2 额度 → 要么装 RDS,要么轮流 shadow 一个。

### 11.5 落地顺序(别一上来做 2 个)
1. **先把单 persona(`cartershi`)跑通**(§1–9,runtime 在 `cartershi` 会话内,不放 Administrator)。
2. 验证大脑经 `a-*` 端点(host.docker.internal:port)能驱动它。
3. **再克隆 persona-b**:建第二个标准用户 + 第二组端口/子域 + 第二个 profile。复制即可,边际成本低。

---

## 12. 安全姿势 — 风险与注意事项(2026-06-10 review)

### 已落地的控制(✅)
MCP 端口零公网面(仅 tailnet)· Tailscale ACL 收紧(只 `100.80.85.62→100.111.25.20:8931/8951/8971`)· Windows 防火墙 ON + 按 Tailscale 网卡 + 限源 · socat 绑私有 `172.17.0.1` · MCP 绑 tailnet IP · E2E WireGuard · cartershi 标准用户 · `approvals.mode: manual`(config.yaml) · 无 token 可泄。

### 🔴 高危
1. **爆炸半径**:a-win/a-cu 能做人在那桌面能做的**一切**(看/点/输入/读/外传)。**大脑安全 = 命脉机安全**——prompt injection(手浏览网页时)/恶意任务/webui 被攻破,都能驱动手操作你的登录态账号。a-win 还开了 `--allow-insecure-remote`(关 Host 校验),唯一闸是 ACL+防火墙。→ **只在这台登"被大脑操作 + 整机被攻陷也能接受"的账号;高风险账号(银行/主邮/主社媒/能付款)绝不登。**
2. **核实人工审批真拦得住手**:webui 实测一次跑了 ~80 个 MCP 调用(含 `a-win Click` 控桌面),未见逐步审批。`approvals.mode: manual` 已配,但**未证实它真的拦截 MCP/computer-use 调用**。→ **实测**:给个触发"对外发送/花钱/改凭证"的任务,看是否停下等确认。

### 🟠 中危
3. **socat 把手暴露给同主机所有容器**:socat 听 `172.17.0.1`(docker0 网关)→ 本机任一容器(含**公网暴露的 silverbullet**、cli-proxy、lark-mcp、n8n)被攻陷即可经 `172.17.0.1:8931` 驱动 Windows 手。tailnet ACL 挡不住这层。→ **收窄 socat 绑定/iptables 限只大脑容器来源**,否则等于"所有同主机容器可信"(silverbullet 是公网面,危险)。
4. **webui/Studio 公网暴露 = 通往手**:破认证=驱动大脑=驱动手。→ **强口令 + mTLS/IP 白名单**,manual 兜底。
5. **RDP**:命脉机要活桌面;RDP 裸开公网=爆破命脉 + 全登录态。→ **RDP 收 tailnet-only / IP 白名单 + 强口令 + NLA**。
6. **Tailscale 账号 = 命门**:账号被攻破可改 ACL/加设备。→ **2FA;确认账号确属你;不加陌生设备;ACL 永不退回 allow-all**。
7. **大脑 LLM = 腾讯 LKEAP(`tc-code`)**:第三方(腾讯)看到大脑全上下文,**含手从登录页取回的快照/截图**。→ 涉敏感账号时意识到数据出境给模型方;高敏任务考虑切 `brain-model`(计量 Anthropic)或评估数据面。

### 🟡 低危/潜伏
- `oauth-haiku-shim` 仍在 compose(profile 隔离、未跑)= 当初封号的 ToS 违规 shim → **别误启,建议删**。
- 常驻化是可用性非安全(断=fail-safe);**做常驻时别把 socat 改回 0.0.0.0、别把 MCP 改回公网绑定**。

### 一句话清单
①这台只登可接受被操作的账号 ②实测审批真拦得住手 ③Tailscale 账号 2FA + ACL 永不放松 ④RDP 收紧 ⑤webui/Studio 强认证+白名单 ⑥收窄 socat 暴露 ⑦别启 haiku-shim ⑧高敏任务注意大脑模型=腾讯、看得到截图。
