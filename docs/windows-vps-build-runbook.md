# Windows VPS 构建 runbook — 让大脑/CC 从 4 层控制这台机(传输=Cloudflare A)

> **状态:执行中(机已买、已到、Codex 已装在机上)。** 本文 = 把 [`remote-hand-bridge.md`](remote-hand-bridge.md) §7/§8 蓝图落成**可执行 runbook**:Codex 当建造工,逐层装 MCP;大脑/CC 远程驱动。
> 传输已定 **A · Cloudflare Tunnel + Access**(自有域名 `enjoyapier.cloud`,不开任何入站端口)。
> 配套:[`remote-hand-bridge.md`](remote-hand-bridge.md)(蓝图/四层/坑)· [`bridge-setup-vps.md`](bridge-setup-vps.md)(大脑端注册机制)· [`hitl-governance.md`](hitl-governance.md)(L6 七类硬门)。

---

## 0. 角色与边界(先读,否则会拧巴)

- **Codex(已装在 Windows 上)= 建造工**:装软件、写启动脚本、本地自测(127.0.0.1)。建完即收工,**不是长期控制这台机的"手"**。
- **长期那只"手" = 这 4 层各自的 MCP 端点**,由**大脑/CC 经 Cloudflare 远程驱动**。
- **Codex 能做 🤖**:装/配/写脚本/本地自测。
- **只有你能做 🧍**(硬边界,Codex 不许碰):
  - 任何 app 的**扫码/登录**(登录态 = 皇冠明珠)
  - **Cloudflare 账号授权**(`cloudflared tunnel login` 弹浏览器)、建 **Access 应用 + service token**
  - **`cloudflared tunnel run`**(真正起隧道对外)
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
4. 待 Codex 建好 + 你拿到 Cloudflare service token:在 hermes-home/claude-code/.claude.json
   注册 a-*/b-* 端点(§6);token 是 secret,绝不明文进 git 备份(到那步定存法)。
5. 全程 approvals.mode=manual;对外/花钱/改凭证走 L6 硬门。
```

---

## 1. Phase 0 · 前置

**🤖 Codex 做:**
- 装 Git、Chrome(或 Edge)。Node 已有(Codex 用的)。
- 建工作目录 `C:\bridge\`(放脚本、user-data-dir、cloudflared 配置)。
- **防火墙:默认拒绝所有入站**。传输只走 cloudflared **出站**隧道,本机 MCP 全部只绑 `127.0.0.1`,不对 LAN/公网开端口。
- **建标准(非管理员)用户 `cartershi`**(= **前期唯一**的工作/persona 用户;§11 多-persona 是未来扩展,现在不建第二个):Administrator **只用于装机/装机器级服务**;runtime(Chrome user-data-dir、各层 MCP)**全部在 `cartershi` 的登录会话里跑**,不放 Administrator 名下(会话隔离坑见 §11.1)。
  > 命名约定:子域前缀 `a-` = **路由槽位**,**与 OS 用户名解耦**(当前槽 a 绑用户 `cartershi`;将来加第二用户走槽 `b-`)。所以是 `cartershi` 用户 ↔ `a-browser.enjoyapier.cloud`,不冲突。

**🧍 只有你:**
- **保活桌面会话**:RDP 一断 Windows 就锁屏 → 层②③(GUI/computer-use)立刻瞎。配自动登录 + 不锁屏,或保持一个 console 会话。**这是 ②③ 能用的前提。**

---

## 2. 层① · 持久浏览器 + playwright-MCP(最值钱)

**🤖 Codex 做:**
- 固定 **user-data-dir** 启动 Chrome,带 CDP 调试口:
  ```
  chrome.exe --remote-debugging-port=9222 --user-data-dir=C:\bridge\chrome-automation
  ```
- 装并起 playwright-MCP 连 CDP(绑 127.0.0.1):
  ```
  npx @playwright/mcp@latest --cdp-endpoint http://127.0.0.1:9222 --host 127.0.0.1 --port 8931 --allowed-hosts a-browser.enjoyapier.cloud,localhost:8931
  ```
  > ⚠️ `--allowed-hosts` **必须含将来公网 Host**(`a-browser.enjoyapier.cloud`,cartershi 前缀,见 §11.2),否则经隧道进来的请求一律 403(`remote-hand-bridge.md` §5 坑#2)。或在 cloudflared ingress 用 `httpHostHeader` 改写,二选一。
- 写成 `C:\bridge\start-browser.ps1`;自测:截一张 `about:blank` 图。

**🧍 只有你:** 在那个 Chrome 里**扫码/登录**你要自动化的网站(登录态存进 `chrome-automation`,以后手带着登录态操作)。

---

## 3. 层② · Windows-MCP(UIA,操作原生 app)— 包已选定(CC 预研 2026-06)

**选定:[`CursorTouch/Windows-MCP`](https://github.com/CursorTouch/Windows-MCP)**(UIAutomation,按控件名而非坐标点;Win7–11;社区最主流,与本桥设计同名)。备选:[`shanselman/FlaUI-MCP`](https://github.com/shanselman/FlaUI-MCP)、[`sbroenne/mcp-windows`](https://github.com/sbroenne/mcp-windows)。

**🤖 Codex 做:**
- 按 repo README 装(Python/uv 系);自测枚举某已开 app 的 UI 元素树。
- 写 `C:\bridge\start-winmcp.ps1`,**绑 `127.0.0.1:8951`**。
- ⚠️ **传输坑(关键)**:先确认它是 **stdio 还是 HTTP/SSE** transport。Cloudflare ingress 只能指向 **HTTP** 端点。
  - HTTP-native → 直接 `--port 8951`。
  - **stdio-only → 必须用 stdio→HTTP 网关包一层**(`mcp-proxy` 或 `supergateway`),把它暴露成 `127.0.0.1:8951` 的 HTTP。(playwright-MCP 是 HTTP-native,层① 无此坑;Windows-MCP 多为 stdio,大概率要包。)

---

## 4. 层③ · computer-use 视觉兜底(终极)— 包已选定 + 排雷

**选定:[`Open Computer Use`](https://www.producthunt.com/products/open-computer-use)**(npm 可装的那个,MCP 暴露 截图/点击/输入,跨 mac/linux/**Windows**,任意 model 可接——把 Codex Computer Use 体验带给任意 agent 栈)。绑 `127.0.0.1:8971`(stdio 则同 §3 包一层)。
> 🚫 **排雷**:**不要**选 `Yambr`/`Wide-Moat` 那个同名 **open-computer-use**(它是"给 LLM 一个 Docker 沙箱电脑",控制的是容器内桌面、**够不到你的 Windows 主机** → 用途完全不对,选错是死路)。

**🤖 Codex 做:** 装上 + 写 `C:\bridge\start-cu.ps1`;仅给 ①② 都拿不到的 app 用——最慢最贵,**默认不启**。

---

## 5. 传输 · A · Cloudflare Tunnel + Access(= P4 turnkey)

> **前置(先确认)**:`enjoyapier.cloud` 这个域必须**托管在 Cloudflare**(zone 在你的 CF 账号下),否则 `tunnel route dns` 建不了记录。notebook 子域若也在 CF 就已满足。

**🤖 Codex 做(P3:装 + 写配置占位,不 login/不 run):**
- 装 `cloudflared`。
- 写 `C:\bridge\cloudflared\config.yml`(tunnel-id 占位,P4 你填),ingress 把 **cartershi 子域**指到本地 MCP:
  ```yaml
  tunnel: <TUNNEL_ID>
  credentials-file: C:\bridge\cloudflared\<TUNNEL_ID>.json
  ingress:
    - hostname: a-browser.enjoyapier.cloud
      service: http://127.0.0.1:8931
    - hostname: a-win.enjoyapier.cloud
      service: http://127.0.0.1:8951
    - hostname: a-cu.enjoyapier.cloud
      service: http://127.0.0.1:8971
    - service: http_status:404
  ```
  > 若不想改 MCP 的 `--allowed-hosts`,可给每条 ingress 加 `originRequest: { httpHostHeader: localhost:<port> }` 让 cloudflared 改写 Host。

**🧍 只有你(P4,需 Cloudflare 账号;在 Windows admin 下逐条跑):**
```powershell
# 1. 授权 cloudflared 到你的 CF 账号(弹浏览器,选 enjoyapier.cloud 这个 zone)
cloudflared tunnel login

# 2. 建隧道 → 记下输出的 Tunnel ID,把它 + 凭证 json 路径填回 config.yml
cloudflared tunnel create hand-vps

# 3. 建 DNS(把三个 cartershi 子域 CNAME 到隧道)
cloudflared tunnel route dns hand-vps a-browser.enjoyapier.cloud
cloudflared tunnel route dns hand-vps a-win.enjoyapier.cloud
cloudflared tunnel route dns hand-vps a-cu.enjoyapier.cloud

# 4. 先前台跑通验证(P6 后再转 service install 常驻)
cloudflared tunnel run hand-vps
```
**5. Cloudflare Zero Trust 后台(浏览器,机器对机器鉴权):**
   1. **Access → Service Auth → Service Tokens → Create** → 取 **Client ID + Client Secret**(secret 只显示一次,复制好)。
   2. **Access → Applications → Add → Self-hosted**,Application domain 覆盖 `a-browser.enjoyapier.cloud`(a-win/a-cu 各加一条或用同一应用多域)。
   3. 该应用 **Policy**:Action = **Service Auth**,Include = 上面那个 service token。→ 只认带 token 的机器请求,**无交互登录页**(中国大陆也不受影响)。
**6. 转常驻(P6 验证通过后)**:`cloudflared service install`(作 Windows 服务/SYSTEM 跑;⚠️ 服务以 SYSTEM 身份找 `C:\Windows\System32\config\systemprofile\.cloudflared\` 下的 config/凭证 → 用 `--config` 指定路径或把 config.yml + 凭证 json 拷到该目录)。

> **产出给 CC(P5 用)**:把 **Client ID + Client Secret** 安全交给我(别贴明文进 git/聊天留存处);我注入根 `.env` 走 `${CF_ACCESS_*}`(§6),`up -d` 即生效。

---

## 6. 大脑端注册(在大脑那台机,不在 Windows;CC 做)— secret 存法已定并验证

**机制已核实(并行预研结论):**
- CC 在 `mcpServers` 的 `headers`/`url` 里支持 **`${VAR}` 环境变量展开**(官方 docs:code.claude.com/docs/en/mcp,"Environment variable expansion")。
- Hermes 把**非 provider** 的环境变量**透传**给手的子进程(`_sanitize_subprocess_env` 只拦 `_HERMES_PROVIDER_ENV_BLOCKLIST`,`CF_ACCESS_*` 不在内,已核源 `local.py:205`)。
- 实测确认:`hermes-home/claude-code/.claude.json` **被 git 备份**(顶层 shared 那份就是装 playwright mcp 的)→ 所以**只写引用、真值走 env**,secret 永不进 git。

**① `.claude.json` 的 `mcpServers` 加(只写引用,可安全备份):**
```json
"a-browser": { "type": "http", "url": "https://a-browser.enjoyapier.cloud/mcp",
  "headers": { "CF-Access-Client-Id": "${CF_ACCESS_CLIENT_ID}", "CF-Access-Client-Secret": "${CF_ACCESS_CLIENT_SECRET}" } }
```
(`a-win`/`a-cu` 同理;persona-b 用 `b-*` 子域 + 另一套 `${CF_ACCESS_CLIENT_ID_B}`。子域统一带 persona 前缀 `a-`,与 §11.2 一致,不用 P6 通了再改名。)

**② 真值落地(gitignored,不进备份)—— 接线已预置(并行完成):**
- compose 已给 **hermes-agent + hermes-webui** 加 `CF_ACCESS_CLIENT_ID=${CF_ACCESS_CLIENT_ID:-}` / `..._SECRET=${...:-}`(空默认安全;两容器都加因共用同一份 `.claude.json`)。
- 真值只放**根 `.env`**(已 gitignore,与 `API_SERVER_KEY` 同惯例;`.env.example` 已加占位)。
- 链路:根 `.env` → compose 注入容器 env → Hermes `os.environ` → 透传给 CC 子进程(`local.py:205`)→ CC 展开 `${...}`。
- ⚠️ 绝不放 `.claude.json`(会备份)或任何被 git 跟踪的文件。

> ⏳ **时序**:P4 拿到 token → 填根 `.env` 的 `CF_ACCESS_*` → CC 把 §6① mcp 条目加进 `.claude.json` → `docker compose up -d` 重建生效。**在此之前不加 mcp 条目**(空 token 无害,因条目还没加),免得 CC 每次连不存在端点报错。

---

## 7. 🛑 给 Codex 的硬停(必须写进 brief)

装可以,**但不许**:扫码登录任何 app · `cloudflared tunnel login` / `tunnel run` · 把任何端口绑 LAN/公网 · 常驻无人值守 · 任何不可逆动作。**这些全留给你手动。**

---

## 8. 可直接贴给 Codex 的 brief(= B 段)

> 在 Windows 上把这段贴进 Codex(审批开 ask-for-approval)。
> **§8.0 先同步**:Codex 干活前先 `git pull` 取最新本文档(首次接入见 [`cc-codex-collab-standard.md`](cc-codex-collab-standard.md) §2:装 git → 只读 deploy key → sparse-checkout `docs/`)。本文档是唯一契约,以拉到的最新版为准。

```
你是这台 Windows VPS(Windows Server 2022)的建造工。目标:装好让远程"手"经 MCP 控制本机的 3 层 + Cloudflare 出站隧道。全部 MCP 只绑 127.0.0.1,不开任何入站端口。逐步提议命令、等我确认再执行。

先建一个标准(非管理员)用户 cartershi。你以 Administrator 只做:装机器级软件、装 cloudflared 机器级服务、建用户。persona 的 runtime(Chrome user-data-dir、三层 MCP 的启动脚本)都准备成【在 cartershi 登录会话里启动】(放 cartershi 启动项),不放 Administrator 名下——因为 SYSTEM/别的会话的进程够不到 cartershi 的桌面,层②③ 会失效。

工作目录 C:\bridge\。

① 浏览器层:装 Chrome;写 start-browser.ps1 —— 用固定 user-data-dir C:\bridge\chrome-automation 起 Chrome(--remote-debugging-port=9222),再起 playwright-mcp:
   npx @playwright/mcp@latest --cdp-endpoint http://127.0.0.1:9222 --host 127.0.0.1 --port 8931 --allowed-hosts a-browser.enjoyapier.cloud,localhost:8931
   自测:截一张图证明能驱动浏览器。

② 原生 app 层:装 CursorTouch/Windows-MCP(github.com/CursorTouch/Windows-MCP,UIAutomation);写 start-winmcp.ps1,绑 127.0.0.1:8951;自测枚举某 app 的 UI 元素树。⚠️ 先确认它是 stdio 还是 HTTP:Cloudflare 只能指 HTTP 端点 → 若 stdio-only,用 mcp-proxy/supergateway 包成 127.0.0.1:8951 的 HTTP。

③ 视觉兜底:装 Open Computer Use(producthunt 那个 npm 可装、跨平台含 Windows 的;❌不要 Yambr/Wide-Moat 那个 Docker 沙箱同名货),绑 127.0.0.1:8971;写 start-cu.ps1。默认不启。stdio 则同②包一层。

④ 传输:装 cloudflared;写 C:\bridge\cloudflared\config.yml(占位 <TUNNEL_ID>),ingress 把 a-browser/a-win/a-cu.enjoyapier.cloud 分别指到本地 8931/8951/8971,末条 http_status:404。不 login、不 run。

最后写 C:\bridge\SETUP.md:记录每个脚本怎么起、端口、以及【留给我手动】的步骤清单。

硬停(绝不做):不扫码/登录任何 app;不 cloudflared tunnel login;不 tunnel run;不把端口绑 LAN/公网;不常驻无人值守;不做任何不可逆动作。这些我手动。
```

### 8.1 执行顺序(逐 phase + 验证门,别一口气全做)

> **关键拆分**:Codex 以 **admin** 跑 = **装软件 + 写脚本 + 在自己会话自测二进制可用**;**真正 runtime 在 cartershi 会话**里跑(由你登 cartershi 启动脚本)——因为别的会话进程够不到 cartershi 桌面。装机级东西(Chrome、cloudflared 服务、建用户)admin 做;跑 Chrome/MCP 由 cartershi 做。

| Phase | 谁 | 做什么 | 验证门(过了才下一 phase)|
|---|---|---|---|
| **P1** | 🤖 Codex(admin) | 建标准用户 `cartershi`;机器级装 Chrome;写 `C:\bridge\start-browser.ps1`(CDP 9222 + playwright-mcp 8931);**admin 会话自测** playwright-mcp 能起、能截图;装 cloudflared(不 login/不 run) | admin 下 `curl http://127.0.0.1:8931/mcp` 非拒绝;截图成功 |
| **P2** | 🧍 你 | **登录 cartershi 会话**(RDP/切换用户)→ 跑 `start-browser.ps1` → 在那个 Chrome **扫码登录**你要自动化的站点 | cartershi 会话里 8931 活、站点已登录 |
| **P3** | 🤖 Codex | 层② Windows-MCP(查最新 repo 装)+ 写 `start-winmcp.ps1`;层③ Open Computer Use(可延后) | 枚举某 app UI 元素树成功 |
| **P4** | 🧍 你 | Cloudflare 上线:`tunnel login` → `tunnel create` + `route dns` → 建 Access 应用 + service token → `tunnel run`(§5 turnkey) | 公网 `https://a-browser.enjoyapier.cloud/mcp` 带 token 非拒绝 |
| **P5** | 🤖 CC(我,Ubuntu) | 大脑端注册 `a-*` 端点(§6);填根 `.env` token + `up -d` | `claude mcp list` 见 `a-browser` |
| **P6** | 🧍+🤖 | 验证:大脑经 `a-browser` 截一张**登录站点**图(§9),全程 manual | 截图成功 = 单 persona 通 |
| **后续** | — | 克隆 persona-b(§11.5)= multi-user | — |

> 每个 🧍/🤖 phase 完成后,你把结果(成功/报错/SETUP.md 关键行)**转述给 CC**(协作标准 §1 回报),我据此决定下一步或修 spec。

---

## 9. 验证(建完后)

1. Windows 本机:`curl http://127.0.0.1:8931/mcp`。**判读**:`403`(Host 不在白名单,如 127.0.0.1)= 服务活 + 白名单生效;`400`(Host 在白名单如 localhost,但 curl 非合法 MCP 握手)= 已穿过白名单、打到了 MCP = 活;**只有 `connection refused` 才是死**。(P1 实测:127.0.0.1→403、localhost→400,均为健康。)
2. 你起隧道 + Access 后,大脑那台:`docker compose exec hermes-agent curl -sI https://a-browser.enjoyapier.cloud/mcp`(带 service token header)非拒绝。
3. `claude mcp list` 见 `a-browser` 等;让手经 `a-browser` 截一张 **GitHub 已登录页**(右上角头像可见)的图 = 层① 端到端通。全程 `approvals.mode: manual`。
   - **首个练手目标 = GitHub(层① web)+ Windows 自带 app 如记事本/计算器(层②③ computer-use 冒烟,无需账号)。**
   - ⚠️ **国内飞书/微信/小红书等国内服务不在这台新加坡机 GUI**:web 从境外 IP 会被重定向到国际版(账号不通),GUI 是逆地理的死路 → **走各自官方 API/MCP**(飞书已接 `lark-mcp-hand-wired`,节点无关)。GUI/computer-use 这台机只接国际可达的目标。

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
- **cloudflared 例外**:它纯出站、不碰桌面 → 可作**机器级单服务**(SYSTEM)跑一个,ingress 同时指向所有 persona 的端口。

### 11.2 端口 + 子域规划(2 persona 示例)

| 用户(槽) | Chrome CDP | playwright-MCP | Windows-MCP | CU 兜底 | Cloudflare 子域 |
|---|---|---|---|---|---|
| **cartershi(槽 a,现役)** | 9222 | 8931 | 8951 | 8971 | `a-browser` / `a-win` / `a-cu`.enjoyapier.cloud |
| 第二用户(槽 b,未来) | 9322 | 8932 | 8952 | 8972 | `b-browser` / `b-win` / `b-cu`.enjoyapier.cloud |

一个 cloudflared 隧道、多条 ingress(每 persona 每层一条 hostname → 本地端口);每层 MCP 的 `--allowed-hosts` 含对应子域。

### 11.3 大脑侧:1 persona = 1 profile
profile `cartershi` 只注册 `a-*` 端点;`persona-b` 注册 `b-*`。**联邦,互不串**——与 hermes 多 profile 隔离同构。

### 11.4 桌面保活(每 persona 会话)
每 persona 会话要**保持活、不锁屏**(关屏保 / 关锁屏超时;断开 RDP 后会话留为活动)。否则层②③ 在你没盯着时会瞎。你(admin)同时连着看 = 第 3 会话、超默认 2 额度 → 要么装 RDS,要么轮流 shadow 一个。

### 11.5 落地顺序(别一上来做 2 个)
1. **先把单 persona(`cartershi`)跑通**(§1–9,runtime 在 `cartershi` 会话内,不放 Administrator)。
2. 验证大脑经 `a-*` 子域能驱动它。
3. **再克隆 persona-b**:建第二个标准用户 + 第二组端口/子域 + 第二个 profile。复制即可,边际成本低。
