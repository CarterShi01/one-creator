# `external/mcp/` — 手的 MCP 工具区

手(Claude Code 等)要拿到「浏览器 / 文件 / 抓取…」这类工具能力,都经 **MCP server** 接进来。
**这是个「功能区」,不是单个工具**:按工具分子目录,每个子目录一台 MCP server,
**具体用哪台、是 OSS 还是自研随时可换** —— 上层只认"网络上有个 MCP 端点能调",不绑定实现。

> 设计原则(承接根 `CLAUDE.md` 的 glue-only / 不锁死):同一作用进同一功能区;能换的就别焊死。
> 跟 [`../router/`](../router/README.md) 同形 —— router 是「调模型」的功能区,这里是「调工具」的功能区。

## 组件一览

| 子目录 | 作用 | 来源 | transport / 消费者 | 端点 / 拉起方式 | 配置在哪 |
|---|---|---|---|---|---|
| `playwright/` | **浏览器自动化**(开页、点选、填表、截图、读 DOM/可达性树) | 第三方 OSS 微软官方 `mcr.microsoft.com/playwright/mcp`(钉 digest) | **HTTP / 常驻服务** | 内网 `http://playwright-mcp:8931/mcp`(宿主调试 `127.0.0.1:8931`) | 根 `docker-compose.yml` 的 `playwright-mcp` |
| `lark/` | **飞书**(收发 IM、日历、读文档/wiki/多维表格) | 第三方 OSS `@larksuiteoapi/lark-mcp`(从 `docker/lark-mcp/` build,vendor 官方含 gnome-keyring) | **HTTP 常驻服务**(用户身份) | 内网 `http://lark-mcp:3000/mcp`(无宿主端口) | `docker-compose.yml` 的 `lark-mcp` + 根 `.env` 凭证 + named volume `lark-data` |

> 两台都是 **HTTP 常驻服务 → 注册给大脑(Hermes config.yaml 的 mcp_servers)**,但消费者口径上
> playwright 也注册给「手」(下面那节讲)。lark 用**用户身份**(OAuth + 持久令牌),首次需一次登录,
> 细节 + runbook 见 [`lark/.gitkeep`](lark/.gitkeep) 和 [`docs/hand-lark.md`](../../docs/hand-lark.md)。
> (lark 最初是 stdio 子进程,为拿持久用户身份改成了服务容器。)

## 拓扑:为什么是「网络服务」而不是「stdio 子进程」

MCP server 有两种跑法:① 客户端把它当子进程 `stdio` 拉起;② 它自己当常驻 HTTP 服务,客户端连 URL。
**本栈一律选 ②**(playwright、lark 都是独立服务容器);只支持 stdio 的件就 vendor 它官方的服务镜像
(lark 就是这么做的——官方 Dockerfile 带 gnome-keyring,`--mode streamable` 暴露 HTTP)。

playwright 这台选 **② HTTP 常驻服务**,理由:
- 手(Claude Code)跑在 `hermes-agent` / `hermes-webui` **容器内**;浏览器(Chromium)很重,
  不该塞进大脑容器里当子进程 —— 单独一个容器隔离干净,崩了不连累大脑。
- 多个手 / 多会话共用同一台 server(同 router 的复用思路)。
- 钉 digest 的预构建镜像,**只配置不 build**(同 cli-proxy-api / silverbullet)。

服务定义在根 `docker-compose.yml` 的 `playwright-mcp`,挂在 `hermes-net`,手在内网用
`http://playwright-mcp:8931/mcp` 直达;宿主 `127.0.0.1:8931` 仅供调试。

## 给手注册(让 Claude Code 用上)

MCP 注册落在手的配置里 —— 即 `CLAUDE_CONFIG_DIR`(= `hermes-home/claude-code/`,**大脑自己的 git 仓**,
不在本 repo)。所以这里只给"怎么注册",真正的写入在 hermes-home 侧执行一次即可。

**法一(推荐):在大脑容器里跑一行 CLI**(user scope,所有 workspace 通用):

```bash
# 进任一带手的容器(agent 或 webui 都行,共用同一份 hermes-home/claude-code)
docker compose exec hermes-agent \
  claude mcp add --transport http --scope user playwright http://playwright-mcp:8931/mcp
# 核对
docker compose exec hermes-agent claude mcp list
```

**法二:直接写 JSON**(写进 `hermes-home/claude-code/.claude.json` 的 `mcpServers`):

```json
{
  "mcpServers": {
    "playwright": {
      "type": "http",
      "url": "http://playwright-mcp:8931/mcp"
    }
  }
}
```

> 注册项随 hermes-home 的 git 备份到 one-creator-notebook,换机重放即可,不必重配。

## 换壳 / 加工具

- **换浏览器实现**(如改 `browser-use` / `browserbase`):换 `playwright/` 这台 server + compose 服务,
  手侧只改注册 URL,其余无感。
- **加新工具**(filesystem / fetch / DB…):在本目录开新子目录 + compose 加一台 server + 给手注册,照本模板。
