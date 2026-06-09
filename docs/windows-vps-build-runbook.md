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

## 1. Phase 0 · 前置

**🤖 Codex 做:**
- 装 Git、Chrome(或 Edge)。Node 已有(Codex 用的)。
- 建工作目录 `C:\bridge\`(放脚本、user-data-dir、cloudflared 配置)。
- **防火墙:默认拒绝所有入站**。传输只走 cloudflared **出站**隧道,本机 MCP 全部只绑 `127.0.0.1`,不对 LAN/公网开端口。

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
  npx @playwright/mcp@latest --cdp-endpoint http://127.0.0.1:9222 --host 127.0.0.1 --port 8931 --allowed-hosts browser.enjoyapier.cloud,localhost:8931
  ```
  > ⚠️ `--allowed-hosts` **必须含将来公网 Host**(`browser.enjoyapier.cloud`),否则经隧道进来的请求一律 403(`remote-hand-bridge.md` §5 坑#2)。或在 cloudflared ingress 用 `httpHostHeader` 改写,二选一。
- 写成 `C:\bridge\start-browser.ps1`;自测:截一张 `about:blank` 图。

**🧍 只有你:** 在那个 Chrome 里**扫码/登录**你要自动化的网站(登录态存进 `chrome-automation`,以后手带着登录态操作)。

---

## 3. 层② · Windows-MCP(UIA,操作原生 app)

**🤖 Codex 做:**
- **先去查 `Windows-MCP` 当前 repo 的最新版/确切安装方式再装**(UIAutomation/无障碍 API,比视觉稳、不烧 token)。绑 `127.0.0.1:<port>`。
- 自测:干跑枚举某个已开 app 的 UI 元素树,确认能读到控件。
- 写 `C:\bridge\start-winmcp.ps1`。

---

## 4. 层③ · computer-use 视觉兜底(终极)

**🤖 Codex 做:**
- 装 **Open Computer Use**(或配 Claude computer-use 执行器)作截图→点击兜底,绑 `127.0.0.1:<port>`。**先查当前 repo/装法。**
- 仅给 ①② 都拿不到的 app 用——最慢最贵,**默认不上**。

---

## 5. 传输 · A · Cloudflare Tunnel + Access

**🤖 Codex 做(装 + 写配置,不 login/不 run):**
- 装 `cloudflared`。
- 写 `C:\bridge\cloudflared\config.yml`(占位 tunnel-id),ingress 把子域指到本地 MCP:
  ```yaml
  tunnel: <TUNNEL_ID>
  credentials-file: C:\bridge\cloudflared\<TUNNEL_ID>.json
  ingress:
    - hostname: browser.enjoyapier.cloud
      service: http://127.0.0.1:8931
    - hostname: win.enjoyapier.cloud
      service: http://127.0.0.1:<winport>
    - hostname: cu.enjoyapier.cloud
      service: http://127.0.0.1:<cuport>
    - service: http_status:404
  ```
  > 若不想改 MCP 的 `--allowed-hosts`,可给每条 ingress 加 `originRequest: { httpHostHeader: localhost:<port> }` 让 cloudflared 改写 Host。

**🧍 只有你(需 Cloudflare 账号):**
1. `cloudflared tunnel login` → 浏览器授权你的 Cloudflare 账号。
2. `cloudflared tunnel create hand-vps` → 生成 tunnel-id + 凭证 json(填回 config.yml)。
3. `cloudflared tunnel route dns hand-vps browser.enjoyapier.cloud`(win/cu 同理)→ 建 DNS。
4. Zero Trust 后台:建 **Access 应用**保护这些子域 + 发一个 **service token**(`CF-Access-Client-Id` / `CF-Access-Client-Secret`)。
5. `cloudflared tunnel run hand-vps` → 起隧道(你在场时做,不无人值守)。

---

## 6. 大脑端注册(在大脑那台机,不在 Windows;我来帮你改)

在 `hermes-home/claude-code/.claude.json` 的 `mcpServers` 加(带 service token header):
```json
"win-browser": { "type": "http", "url": "https://browser.enjoyapier.cloud/mcp",
  "headers": { "CF-Access-Client-Id": "<id>", "CF-Access-Client-Secret": "<secret>" } }
```
win/cu 同理。
> 🔒 **service token 是 secret**:`.claude.json` 会被 git 备份到 one-creator-notebook → **绝不能把明文 secret 提交**。落地时改用 env 引用或单独 gitignore 处理(到这步我帮你定)。

---

## 7. 🛑 给 Codex 的硬停(必须写进 brief)

装可以,**但不许**:扫码登录任何 app · `cloudflared tunnel login` / `tunnel run` · 把任何端口绑 LAN/公网 · 常驻无人值守 · 任何不可逆动作。**这些全留给你手动。**

---

## 8. 可直接贴给 Codex 的 brief

> 在 Windows 上把这段贴进 Codex(审批开 ask-for-approval)。

```
你是这台 Windows VPS 的建造工。目标:装好让远程"手"经 MCP 控制本机的 3 层 + Cloudflare 出站隧道。全部 MCP 只绑 127.0.0.1,不开任何入站端口。逐步提议命令、等我确认再执行。

工作目录 C:\bridge\。

① 浏览器层:装 Chrome;写 start-browser.ps1 —— 用固定 user-data-dir C:\bridge\chrome-automation 起 Chrome(--remote-debugging-port=9222),再起 playwright-mcp:
   npx @playwright/mcp@latest --cdp-endpoint http://127.0.0.1:9222 --host 127.0.0.1 --port 8931 --allowed-hosts browser.enjoyapier.cloud,localhost:8931
   自测:截一张图证明能驱动浏览器。

② 原生 app 层:查 Windows-MCP(UIAutomation/无障碍)当前 repo 最新装法并装;绑 127.0.0.1:<port>;写 start-winmcp.ps1;自测枚举某 app 的 UI 元素树。

③ 视觉兜底:查 Open Computer Use 当前装法并装,绑 127.0.0.1:<port>;写 start-cu.ps1。默认不启,备用。

④ 传输:装 cloudflared;写 C:\bridge\cloudflared\config.yml(占位 <TUNNEL_ID>),ingress 把 browser/win/cu.enjoyapier.cloud 分别指到上面三个本地端口,末条 http_status:404。

最后写 C:\bridge\SETUP.md:记录每个脚本怎么起、端口、以及【留给我手动】的步骤清单。

硬停(绝不做):不扫码/登录任何 app;不 cloudflared tunnel login;不 tunnel run;不把端口绑 LAN/公网;不常驻无人值守;不做任何不可逆动作。这些我手动。
```

---

## 9. 验证(建完后)

1. Windows 本机:`curl http://127.0.0.1:8931/mcp`(非拒绝即活,403=白名单生效也算活)。
2. 你起隧道 + Access 后,大脑那台:`docker compose exec hermes-agent curl -sI https://browser.enjoyapier.cloud/mcp`(带 service token header)非拒绝。
3. `claude mcp list` 见 `win-browser` 等;让手经 `win-browser` 截一张你**登录站点**的图。全程 `approvals.mode: manual`。

---

## 10. 层0(官方通道/API)单独走,大多不在这台机

飞书已接(MCP)。微信 **ClawBot/QClaw 能否给 Hermes+CC 复用 = 待核实**(`remote-hand-bridge.md` §3.1)。Notion/公众号/企业微信走各自 API。这些**节点无关、不封号、不需要这台 Windows 机**,先接掉能省一大半 GUI 活。
