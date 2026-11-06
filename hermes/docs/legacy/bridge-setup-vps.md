---
doc: runbook
title: "VPS ↔ Mac 桥 — VPS 这一端落地(夜间预备 + 晨间清单)"
status: external-package
summary: "VPS 这一端落地(夜间预备 + 晨间清单)"
last_reconciled: "2026-07-03"
---

# VPS ↔ Mac 桥 — VPS 这一端落地(夜间预备 + 晨间清单)

> 目标:让 VPS 上的「手」(Claude Code,跑在 hermes-agent/webui 容器内)能用 Mac 上经 Tailscale 暴露的两个 MCP:
> - **mac-codex**(Mac 通用手,Codex-as-MCP 经 mcp-proxy → HTTP,Mac 上 `:8930`)
> - **mac-browser**(登录态 Chrome,playwright-mcp,Mac 上 `:8931/mcp`)
>
> 本文 = 夜间已勘明的现状 + 可直接套用的草稿 + **晨间人工步骤**。夜间未改任何生效配置、未装 Tailscale、未重启服务。

---

## ① 现状:MCP 是怎么注册给「手」的(已勘明)

**注册不在 Hermes/大脑 config,而在「手」(Claude Code)的配置里**:
- 文件:**`hermes-home/claude-code/.claude.json`** 的 `mcpServers`(= `CLAUDE_CONFIG_DIR`;随 hermes-home git 备份到 oc-brain-bus,换机重放)。
- 现有条目(HTTP MCP 的标准格式):
  ```json
  "mcpServers": {
    "playwright": { "type": "http", "url": "http://playwright-mcp:8931/mcp" }
  }
  ```
- 两种写法（共享工具面 owner 见 `substrate/tool_access/`）:
  1. **CLI**:`docker compose exec hermes-agent claude mcp add --transport http --scope user <name> <url>`
  2. **直接改 JSON**:在上面 `mcpServers` 加键。
- 现有 `playwright` 的 URL 是 **hermes-net 内网名**(`playwright-mcp:8931`)——容器到容器,直达。**Mac 的 MCP 不在 hermes-net 内**,见 ③。

## 🚨 ② 关键坑:容器够不到宿主 tailnet(必须先解,否则注册了也连不上)

- 「手」跑在 **hermes-agent / hermes-webui 容器**(docker 网桥 hermes-net)。
- Mac 经 Tailscale 暴露在 **VPS 宿主的 tailnet(100.x.y.z)**。
- **容器默认无法路由到宿主的 100.x** → 直接注册 `http://<MAC_TAILNET_IP>:8930` 会失败。
- compose 当前**没有** `extra_hosts` / host-gateway。

**解法(晨间二选一,推荐 A):**

**A. 宿主中转(轻,推荐)** —— 宿主有 tailscale(够到 Mac),容器经 `host.docker.internal` 够到宿主:
1. compose 给 `hermes-agent` 和 `hermes-webui` 各加:
   ```yaml
   extra_hosts:
     - "host.docker.internal:host-gateway"
   ```
2. 宿主跑两条 TCP 转发(把宿主端口转到 Mac 的 tailnet):
   ```bash
   # 需要 socat:sudo apt-get install -y socat
   socat TCP-LISTEN:8930,fork,reuseaddr TCP:<MAC_TAILNET_IP>:8930 &
   socat TCP-LISTEN:8931,fork,reuseaddr TCP:<MAC_TAILNET_IP>:8931 &
   ```
   (生产可包成 systemd;先手动验证通了再说。)
3. 手侧注册 URL 用 **`http://host.docker.internal:8930`** / `:8931`(见 ③ 草稿)。

**B. 容器内跑 Tailscale(重)** —— 让 agent 容器自己进 tailnet,直连 Mac 100.x。改动大、不推荐起步。

> ⚠️ 注意:`extra_hosts` 是改 compose + 重建容器(我夜间没动);socat 监听**只绑宿主、别绑公网**;Tailscale ACL 限只 VPS 够到 Mac。

## 🚨 ②.5 Host 头白名单坑(夜间补验时实测发现)

playwright-mcp(和大多数 HTTP MCP)有 **Host 头校验**。实测:宿主 `curl http://127.0.0.1:8931/mcp` 返回 **403**——因为现有服务只允许 `--allowed-hosts playwright-mcp:8931,localhost:8931`,而我的 Host 头是 `127.0.0.1:8931`,不在名单。
- **结论 ①**:403 = 服务活着 + 白名单生效(不是坏了)。
- **结论 ②(关键)**:解法 A 下容器访问 `http://host.docker.internal:8930` 时,Host 头 = `host.docker.internal:8930`(socat 是裸 TCP 转发,Host 原样透传)。→ **Mac 端两个 MCP 必须把 `host.docker.internal:8930` / `:8931` 加进各自的 `--allowed-hosts`(或关掉 host 校验),否则容器请求一律 403。**
- → 这条要带给 **Mac 端 `~/bridge/SETUP.md`**:启动 playwright-mcp / codex-proxy 时加 `--allowed-hosts host.docker.internal:8931`(playwright)、对应 host 给 proxy。
- socat 状态:**夜间已查 = 未装**,晨间 `sudo apt-get install -y socat`。

## ③ 待填的注册草稿(晨间填 IP 后套用)

**采用解法 A 时**,在 `hermes-home/claude-code/.claude.json` 的 `mcpServers` 里**加这两条**(保留现有 `playwright`,别动它):
```json
"mac-codex":   { "type": "http", "url": "http://host.docker.internal:8930/mcp" },
"mac-browser": { "type": "http", "url": "http://host.docker.internal:8931/mcp" }
```
> - 路径尾巴(`/mcp` 等)以 Mac 端两个 server 实际暴露的为准(Codex 经 proxy 的路径见 Mac 的 `~/bridge/SETUP.md`)。
> - 若改用解法 B(容器内 tailscale),URL 直接用 `http://<MAC_TAILNET_IP>:8930` / `:8931`。
> - 等价 CLI:`docker compose exec hermes-agent claude mcp add --transport http --scope user mac-codex http://host.docker.internal:8930/mcp`(browser 同理)。

## ④ Tailscale(VPS 侧):未装,留给你
```bash
# 装(需 sudo):
curl -fsSL https://tailscale.com/install.sh | sh
# 连(需浏览器授权,和 Mac 同一 tailnet/账号):
sudo tailscale up
tailscale ip -4        # 记下 VPS 的 tailnet IP(给 Mac 端 ACL 用)
```

---

## ⑤ 晨间人工清单(按序)

**两端 Tailscale**
1. VPS:装 tailscale + `sudo tailscale up`(④)。
2. Mac:`tailscale up` 授权;`tailscale ip -4` 取 **Mac 的 tailnet IP**(= `<MAC_TAILNET_IP>`)。
3. Tailscale ACL:只放行 VPS 节点够到 Mac 的 8930/8931。

**Mac 端起服务**(详见 Mac 的 `~/bridge/SETUP.md`)
4. 在那个 Chrome 里登录你要调试的站点;启动 `start-codex-mcp.sh`、`start-browser-mcp.sh`(填好 `<MAC_TAILNET_IP>`)。

**VPS 端打通容器→Mac(解法 A)**
5. compose 给 agent+webui 加 `extra_hosts: host.docker.internal:host-gateway`;
6. 宿主装 socat 并起两条转发到 `<MAC_TAILNET_IP>:8930/8931`(②);
7. 把 ③ 两条加进 `hermes-home/claude-code/.claude.json` 的 `mcpServers`;
8. `docker compose up -d`(重建 agent/webui 让 extra_hosts 生效)。

**验证**
9. 容器内能连:`docker compose exec hermes-agent curl -sI http://host.docker.internal:8931/mcp`(非拒绝);
10. `docker compose exec hermes-agent claude mcp list` 看到 `mac-codex` / `mac-browser`;
11. 让手:① 经 `mac-codex` 在 Mac 跑个小任务(如 `screencapture` 截图);② 经 `mac-browser` 截一张你**登录站点**的图。

> 安全:全程 Tailscale 私网,不对公网暴露;`approvals.mode: manual` 保持;登录态浏览器属高危,逐动作人工确认。

---

## 夜间已做 / 未做
- ✅ 已做:勘明注册位置/格式;发现并写清「容器够不到宿主 tailnet」坑 + 解法;起草两条 MCP 条目;查明 Tailscale 未装并备好指引;本文成稿。
- ⛔ 未做(留给你,按硬停):未 `tailscale up`、未装 Tailscale(需 sudo)、未改 `.claude.json`/compose、未起 socat、未重启任何服务、未对公网暴露。
