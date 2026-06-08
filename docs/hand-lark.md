# 手:Lark / 飞书 —— 经官方 MCP(读 + 发消息 + 日历)

第三个能力接入,但**不是裸 CLI,是 MCP**:Lark 本体是远程 OpenAPI,大脑原生说 MCP
(参 [workmode-pattern](workmode-pattern.md) 的"远程 API 型→MCP")。用**官方** [larksuite/lark-openapi-mcp](https://github.com/larksuite/lark-openapi-mcp),
无第三方信任风险。

## 已定方案(2026-06-08)

- **能力**:收发 IM 消息 + 日历 + 读文档/知识库/多维表格 —— 官方 MCP **全覆盖**。
- **身份**:**机器人/应用身份**(tenant)→ **无需 OAuth 登录**,只要 `app_id + app_secret`。
- **不做**(官方 MCP 硬限制):写/编辑飞书云文档、文件上传下载。将来要,再评估第三方件(cookie 鉴权,需审信任)。
- **接法**:stdio MCP,由 Hermes 当子进程拉起(agent 容器有 node/npx;v0.15.1 已修 Docker 下 `npx` 解析)。
- **密钥**:`config.yaml` 支持 `${ENV}` 引用(`cli.py:_expand_env_vars`)→ secret 放 gitignored `hermes-home/.env`,**不进版本控制**。

## 分工:你建应用(你的密钥)→ 我接线

### A. 你做(飞书开放平台,要你的账号)

1. https://open.feishu.cn → 开发者后台 → **创建企业自建应用**。
2. **应用功能 → 机器人**:开启机器人能力(否则发不了 IM)。
3. **权限管理**,按这三类加 scope(加完要**创建版本并发布**才生效;自建应用你自己是管理员,自助通过):
   - **消息**:`im:message`(收发单聊/群消息)、`im:message:send_as_bot`、`im:chat:readonly`
   - **日历**:`calendar:calendar`(或只读 `calendar:calendar:readonly`)
   - **云文档(只读)**:`docs:document:readonly`、`wiki:wiki:readonly`、`bitable:app:readonly`、`drive:drive:readonly`
   > scope ID 名称随飞书版本略有出入;以权限管理 UI 里按"能力"勾选为准。lark-mcp 某次调用若报权限不足,按提示补对应 scope 再发布版本即可。
4. **凭证与基础信息** 里拿到 **App ID** 和 **App Secret**。
5. 把它们填进 **`hermes-home/.env`**(gitignored,**不要**填进 config.yaml):
   ```
   LARK_APP_ID=cli_xxxxxxxx
   LARK_APP_SECRET=xxxxxxxxxxxxxxxx
   ```
6. (要给自己发消息)把这个机器人**加到你要接收通知的群**,或在应用里开通单聊。

### B. 我做(密钥就位后)

在 `hermes-home/config.yaml` 的 `mcp_servers` 下加(与 playwright 并列):

```yaml
mcp_servers:
  playwright:
    url: http://playwright-mcp:8931/mcp
  lark:                                   # 官方飞书 MCP(stdio,Hermes 拉起)
    command: "npx"
    # preset.default(IM/文档/多维表格)+ calendar 预设 = 24 工具(host 实测)
    args: ["-y", "@larksuiteoapi/lark-mcp", "mcp",
           "-a", "${LARK_APP_ID}", "-s", "${LARK_APP_SECRET}",
           "-t", "preset.default,preset.calendar.default"]
    connect_timeout: 60
    timeout: 120
```

> **host 已验**(2026-06-08):server v0.5.1 起,24 工具 = IM(`im_v1_message_create/list`、`im_v1_chat_*`)
> + 日历(`calendar_v4_calendarEvent_*`、`freebusy_list`)+ 文档(`docx_*`、`wiki_*`)+ 多维表格(`bitable_v1_*`)。
> stderr 的 `libsecret-1.so.0` 警告只关用户-token 本地加密存储,**tenant 模式不用,无害**。
> ⚠️ 注意:默认预设含一些**写**工具(bitable 记录、日历建会、docx import)——能不能真写**由飞书应用的 scope 决定**;
> 只给只读 scope 时,写工具调用会在 API 层被拒(非工具层),符合"读为主"的意图。

> 作用域:写在**顶层** `config.yaml` = 全 profile 共享这只手(Lark 是大脑通用能力)。
> 不想让某 profile 用,在其 profile config 里覆盖。

### C. 一起验证(改完重启 agent)

```bash
sudo docker compose restart hermes-agent      # 或 up -d,让它重读 config + 拉起 lark-mcp
# 看 MCP 是否连上、工具是否注册:
sudo docker compose exec hermes-agent hermes --version
# 在 webui/会话里让大脑跑一句端到端:
#   "用 lark 给我发条测试消息" / "列我今天的日历"
```

或在会话里 `/reload-mcp` 热加载,再 `/tools` 看 lark:* 工具是否出现。

## 已知边界 / 旗子

- **只读为主 + 发消息**:能读文档/日历/消息、能发 IM;**不能编辑文档/传文件**(官方限制)。
- **数据流向**:走飞书云(本就是你的 IM)。这是 comms 工具,合理;但**别把私人 notebook 内容当数据喂给飞书侧**——隐私硬线照旧。
- **context 成本**:默认预设工具较多,每会话占 token。若嫌重,用 `-t` 收窄到只 IM+日历+文档读。
- **token-mode**:当前 tenant(机器人身份)。将来要"以你本人身份"操作,得加 `--oauth --token-mode user_access_token` 并在容器里走一次 OAuth 登录(redirect localhost:3000)——非现在范围。
