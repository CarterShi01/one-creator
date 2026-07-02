---
doc: reference
title: ".env 地图 —— 哪个 .env、谁读、装什么"
status: current
summary: ".env 地图 —— 哪个 .env、谁读、装什么"
last_reconciled: "2026-07-03"
---

# .env 地图 —— 哪个 .env、谁读、装什么

`.env` 分层不是冗余,是 **least-privilege**:不同消费者、不同信任边界,不该混一个文件。
填密钥前对一下这张表,别再填错位置(教训:NOTION_TOKEN 曾被误填进仓库根 `./.env`)。

## 真 .env(装密钥,全部 gitignored)

| 文件 | 谁读它 | 装什么 | 例 |
|---|---|---|---|
| **`./.env`**(仓库根) | **docker-compose**(部署栈层) | 栈级配置 + 栈密码 | `UID`/`GID`、`HERMES_WEBUI_PASSWORD`、`HERMES_STUDIO_PASSWORD`、`API_SERVER_KEY`、`SB_USER`、`HANDS_WORKSPACE` |
| **`./hermes-home/.env`** | **Hermes 大脑**(容器内,`config.yaml` 的 `${}` 展开) | 大脑 app / MCP 密钥 | `LARK_APP_ID`/`LARK_APP_SECRET`、**`NOTION_TOKEN`** |
| **`./hermes-home/profiles/<p>/.env`** | **该 profile** | per-profile 专属配置 | notebook-manager: `OBSIDIAN_VAULT_PATH`(dev/cto/qa 等为空占位) |
| `./external/router/oauth-haiku-shim/.shim.env` | oauth-haiku-shim 服务(**已停用**) | 订阅 token | 见 `oauth-haiku-shim-caused-account-ban`,别启用 |

> 注:`hermes-home/` 整个目录被根 `.gitignore` 排除,且是独立 git repo(随 `backup.sh` 进 one-creator-notebook)。
> 所以 `hermes-home/.env` 不进 one-creator 仓,但有备份;`./.env` 仅本地。

## 非密钥(模板 / 别人项目的示例 —— 不用管)

| 文件 | 含义 |
|---|---|
| `./.env.example`、`./hermes-home/.env.example` | 模板,**该提交**,无真值 |
| `./team/reference/oh-my-hermes/**/.env.example` | vendored 内容源 oh-my-hermes 自带的示例(SUPABASE/VERCEL 等占位,不是你的密钥) |

## 防呆规则

1. **密钥往哪放看"谁读"**:大脑/MCP 用的(Notion、Lark、模型 key)→ `hermes-home/.env`;部署栈用的(webui 密码、UID)→ 根 `./.env`;某 profile 专属 → 该 profile 的 `.env`。
2. **改了大脑 `.env` 后**:Hermes 不会自动重读 —— 改 MCP 相关的要在 webui 跑 `/reload-mcp`;改其它的可能要重启对应服务。
3. **不要合并成一个 mega-.env**:会把栈管理员密码暴露给大脑进程等不需要它的消费者,破坏 least-privilege。
4. **备份别留明文密钥**:`.env.bak*` / `.env.*.bak` 已加进 `.gitignore`;临时备份用完即删,别留在仓库里(曾有个含真密钥的 `.env.bak` 未被忽略,已清理)。

## 添加新密钥的速查

- 新 MCP / 大脑外部服务 token → `hermes-home/.env` + `config.yaml` 里用 `${VAR}` 引用 → `/reload-mcp`。
- 新部署栈参数/口令 → 根 `./.env`(docker-compose 引用)→ 重启对应 service。
- 三个真 `.env` 顶部都有一行注释标明"本文件由谁读取",填之前扫一眼。
