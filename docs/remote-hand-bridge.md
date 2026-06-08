# 远程「手」桥 — CC/大脑驱动一台远程 Windows 机器(最终方案 · ⏸️ 待买机执行)

> **状态:架构已定稿,待买专用 Windows VPS 后执行。** 在一台**专用、可丢弃、隔离的 Windows VPS** 上做,**不在个人机/Mac 上做**。
> 本文 = 最终执行蓝图:目标、为什么 Windows、万能手分层、传输二选一、per-app 决策、坑、prompt、落地清单。
> 配套:[`bridge-setup-vps.md`](bridge-setup-vps.md)(大脑这端注册机制,大脑端不变)· [`super-team-map.md`](super-team-map.md) §4(7 类执行载体)· [`hitl-governance.md`](hitl-governance.md)(L6 七类硬门)。

---

## 0. 想做什么(一句话)
买一台 **Windows VPS**,上面**装原生 app(微信/飞书/Notion/未来 XXX)+ 持久登录态(扫码一次)**,跑一套**能操作浏览器和这些 app 的"万能手"**,**包成 MCP** 让 **CC(及未来 Hermes)经网络驱动**。我只做**扫码认证**这类一次性人工动作,其余链路的复杂配置由这台机承担。原则:**手跑在资源(登录态/app)所在处**。

## 1. OS 决策:必须 Windows(Linux 出局)
- 需求是**装并操作原生桌面 app**:微信 PC、飞书桌面、Notion 桌面…,且要**扫码登录**。这些(尤其**微信 PC**)是 Windows/Mac 原生 app,**Linux 跑不了** → 没有 Mac → **Windows VPS**。
- 仍用**专用、隔离、可丢弃**的 VPS,不用个人机:这台机握你**全部登录态 = 皇冠明珠**,被攻陷半径限于这台,不波及个人机。

## 2. 万能手 = 分层(关键修正:不是 Codex)
> ⚠️ **关键变化(2026-05)**:Codex 现在**也有 computer use**(Windows 2026-05-29 起,看屏/点击/打字)。但**不要用 Codex 当这个万能手**,三个硬理由:
> ① **中国/封号风险**:OpenAI 不在中国大陆展业,computer use 还排除 EEA/UK/瑞士;把核心基础设施压在能封你号的供应商上 = 重蹈 `oauth-haiku-shim` 被封覆辙(见记忆)。
> ② **Codex 的 computer use 不是"给 CC 调的 MCP"**:它是 Codex 自己操作 GUI,**Windows 仅前台、不支持 headless、不对外暴露成工具**——对不上"配成 MCP 让 CC 联动"。(旧版本文把 `codex mcp-server` 暴露的 shell/编码能力误当成"操作 app"。)
> ③ **栈一致**:大脑和 CC 都是 Claude,让"操作界面的脑"也用 Claude(computer-use),省一供应商 + 避开 ①②。

**分层方案(浏览器走①,原生 app 走②;都在 Claude 上):**

| 层 | 操作什么 | 用什么(MCP) | 特性 |
|---|---|---|---|
| **① 持久浏览器(先做,最值钱)** | 带登录态的**网站** | 持久 user-data-dir 浏览器 + **playwright-MCP(已有)/ browser-use**(CDP `--remote-debugging-port`) | 稳、省、快;**登录态持久化**是核心省时点 |
| **② last-mile GUI(补位)** | **非 web 的原生 app** | **Windows-MCP**(UI Automation 无障碍 API,优先:更稳/不烧视觉 token);**Open Computer Use / Claude computer-use**(截图视觉,兜底:UIA 不行时,如微信) | 慢/贵/长流程易错 → 只当兜底 |

> 原则(Open Computer Use 官方亦如此):**computer-use 是"最后一公里",不是默认。** 有 API 走 API,有 web 走浏览器,只剩 GUI 才上视觉点击。

## 3. per-app 决策:API > web > GUI(别全用 GUI 点)
你列的 app 大多**不该 GUI 自动化**:

| app | 怎么接 | GUI? |
|---|---|---|
| **飞书** | **Lark API/MCP(已接)** | ❌ 走 API |
| **Notion** | **Notion 官方 API/MCP**(桌面版=web 套壳) | ❌ 走 API |
| **微信** | 见 §3.1 | ⚠️ 唯一真要 GUI |
| 未来 XXX | **先查 API/web,有就走那条** | GUI 最后兜底 |

### 3.1 微信 = 这套方案唯一的真风险点
- 个人微信**无官方 API + 有反自动化检测 + ToS 禁止**,**自动化操作个人号有封号风险**;Qt 原生 app、无障碍暴露差 → 多半得走**视觉 computer-use**(最脆那条)。
- **规避(强烈建议)**:客户/业务消息 → **企业微信(WeCom)有完整 API**;内容发布 → **公众号官方 API**(`external/mcp/wechat-mp`);真要自动化个人微信 → **专用小号 + 低频 + 逐动作人工确认**,绝不拿主号无人值守跑。

## 4. 传输:二选一(都不裸暴露公网)
> 这台机的 MCP 端点 = **以你身份操作一切**;MCP-over-HTTP 鉴权很弱。**绝不能把端口解析到公网裸开**(公网每天被全量扫端口,扫到即被以你身份控制全部账号——比 `notebook.enjoyapier.cloud` 危险一个数量级,**别套用 notebook 的公开模式**)。
> "有个公网域名" ≠ "对公网开放",两者必须拆开。

| 方案 | 自有域名? | 公网可访问? | 配置 | 判 |
|---|---|---|---|---|
| 域名→VPS IP + MCP 端口开放 | ✅ | ❌ **全开** | 最少 | 🔴 **绝不** |
| **A. Cloudflare Tunnel + Access**(推荐,要自有域名选它) | ✅ `hand.enjoyapier.cloud` | 仅持 service token 者 | 中 | ✅ |
| **B. Tailscale**(最省心) | ❌(用 `*.ts.net` MagicDNS) | 仅你 tailnet 设备 | 最少 | ✅ |

### 4.A Cloudflare Tunnel + Access(自有二级域名,推荐)
- VPS 跑 **cloudflared**(**出站隧道,不开任何入站端口**,真实 IP 不暴露);Cloudflare 把 `hand.enjoyapier.cloud` 指到隧道。
- 前置 **Cloudflare Access + service token**(机器对机器,`CF-Access-Client-Id` / `CF-Access-Client-Secret` 两个 header)——无 token 的请求到不了 MCP。**公网可解析、非公网可访问。**
- **额外好处:顺手干掉 §5.1 容器→tailnet 的 socat 坑**——大脑容器直接 `https://hand.enjoyapier.cloud` 调,带两个 header,无需 socat/host.docker.internal。
- CC/Hermes 注册:`.claude.json` 的 `mcpServers` 那条 `type: http` 加 `headers`(放 service token)。
- ⚠️ Access **交互式登录页**在中国大陆可能慢/不稳,但这里是 **service token(机器对机器,不走登录页)**,不受影响;cloudflared 出站隧道正常。

### 4.B Tailscale(备选,最省心)
- 两端装客户端 + `tailscale up`,ACL 限**只大脑 VPS 够到**远程机;MCP 只绑 tailnet IP。
- 没自有域名(用 `*.ts.net`),且大脑容器要 socat 中转(§5.1)。
- 其实不算"配私网":装客户端 + `up` 就完了,比"正确保护一个公网端点"还少。

> 真正的取舍是 **A 自有域名 vs B 最省心**,不是"公网裸开 vs 私网"。

## 5. 已勘明的坑(实读/实测,别再踩)
1. **(仅方案 B)容器够不到宿主 tailnet**:大脑「手」跑在 docker 容器(网桥),远程机在宿主 tailnet(100.x);容器发往 100.x 源地址是 172.x、无法回程 → 必须**宿主中转**:`socat` 转发 + compose 给 agent/webui 加 `extra_hosts: ["host.docker.internal:host-gateway"]`,注册 URL 走 `http://host.docker.internal:<port>`。**方案 A 走公网 HTTPS,无此坑。**
2. **Host 头白名单 403**:远程 MCP 的 `--allowed-hosts` 必须含容器实际发的 Host(方案 B:`host.docker.internal:8930/8931`;方案 A:`hand.enjoyapier.cloud`),否则一律 403(已用现有 playwright-mcp 实测印证)。
3. **Windows VPS 需活桌面会话(非 headless)**:GUI 自动化 + 前台操作需桌面真在渲染 → 保持一个活的 RDP/console 会话(或自动登录 + 虚拟显示);agent "独占"那个桌面,你 RDP 连上去监督/扫码。
4. **扫码工作流**:你 RDP 进去打开 app,**手机扫码一次** → 登录态存进 app 本地数据 → 之后 agent 操作已登录 app。这就是"我只做扫码认证"。
5. **Codex(若仍作编码手用)是 stdio** → 跨机要 mcp-proxy(stdio→HTTP);playwright-MCP / Windows-MCP 看实现,原生 HTTP 的不用代理。

## 6. 安全姿势(纵深防御,门口 + 里面两层)
传输层(§4)只守门口。机器仍是皇冠明珠:
- `approvals.mode: manual`;**敏感动作逐个人工确认**;命中**对外发送 / 花钱 / 删数据 / 改凭证 → L6 七类硬门**(super-team-map §6.2)。
- **绝不无人值守跑微信**;微信用专用小号(§3.1)。
- 只暴露必要 MCP;service token / tailnet ACL 收到最小;定期轮换 token。

## 7. 可直接用的 prompt(未来贴给远程机;备环境,不授权/不登录/不暴露)
```
为"CC/大脑 ↔ 远程 Windows 手"的桥准备【本机这一端】:① 持久浏览器+playwright-MCP(精确)② Windows-MCP / Open Computer Use(操作原生 app,兜底视觉)。
今晚把不需我授权/登录的做了,留晨间清单。
A) 浏览器层:Chrome/Edge --remote-debugging-port=9222 --user-data-dir=...automation;
   playwright-mcp --cdp-endpoint http://127.0.0.1:9222 --host 127.0.0.1 --port 8931。
B) 原生 app 层:装 Windows-MCP(UIA);干跑自测枚举某 app 的 UI 元素;备 Open Computer Use 作视觉兜底。
C) 传输(择一):
   A 方案 → 装 cloudflared,配 tunnel 指 hand.enjoyapier.cloud,前置 Cloudflare Access(service token);--allowed-hosts 含 hand.enjoyapier.cloud。
   B 方案 → 装 Tailscale(不 up);MCP 绑 tailnet IP;--allowed-hosts 含 host.docker.internal:8931。
做:装 node/浏览器/MCP/cloudflared 或 tailscale(验证可用);写启动脚本(占位符);干跑自测(--help、调试端口、截图、枚举 UI);写 SETUP.md(晨间:起隧道/up、扫码登录各 app、起两端点)。
硬停:不登录/不 tunnel up/不 tailscale up/不绑公网裸开/不常驻/不可逆。
```

## 8. 恢复/执行时从这里开始
1. 买 Windows VPS;装微信/飞书/Notion 桌面 app;保持活桌面会话(RDP/自动登录)。
2. 选传输:**A**(自有域名)装 cloudflared + 配 `hand.enjoyapier.cloud` + Cloudflare Access(service token);或 **B** 装 Tailscale + `up` + ACL。
3. 落地两层 MCP:① 持久浏览器 + playwright-MCP;② Windows-MCP(+ Open Computer Use 兜底)。设 `--allowed-hosts`。
4. 大脑/CC 端:在 `.claude.json` 加 MCP 注册(方案 A:`type: http` + service-token headers,URL=公网域名;方案 B:加 `extra_hosts` + socat + `host.docker.internal` URL)。`up -d` 重建。
5. 你 RDP 进去**扫码登录各 app**(一次性)。
6. 验证:`claude mcp list` 见端点;经浏览器截一张登录站点图;经 Windows-MCP 枚举某 app UI。全程 manual approval。
7. per-app 接入按 §3:飞书/Notion 走 API,微信走 §3.1(小号/WeCom/公众号优先)。

---

## 为什么记这篇(免得重做功课)
最终架构已定:**Windows(原生 app 必需)+ 分层万能手(浏览器 playwright + 原生 app Windows-MCP/视觉兜底,on Claude 不用 Codex)+ 传输二选一(Cloudflare Tunnel+Access 自有域名 / Tailscale 省心)+ API>web>GUI per-app + 微信封号规避 + L6 硬门**。Codex computer-use 现状、computer-use MCP 选型、容器→tailnet 与 Host-403 坑、Windows 活桌面会话、Cloudflare 隧道避坑——均已调研/实测。买机后直接照此执行。
