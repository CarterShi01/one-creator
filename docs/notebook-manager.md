---
doc: reference
title: "NotebookManager —— 笔记管家 profile"
status: current
summary: "NotebookManager —— 笔记管家 profile"
last_reconciled: "2026-07-03"
---

# NotebookManager —— 笔记管家 profile

把个人笔记库(`notebook`:`growth/` `knowledge/` `daily/`)当一个"项目"来管,
养成互联、可复利、自己拥有的纯 Markdown 知识图谱。是 [WorkMode 模式](workmode-pattern.md)
的一个实例:一只手(Claude Code)+ 一个 role(notebook-manager)+ 它**专属**的 CC 配置
(装了 claude-obsidian),与 architect/backend/qa 互不污染。

## 组成

- **角色定义**(`hermes-home/profiles/notebook-manager/`,随 one-creator-notebook 备份):
  `SOUL.md`(身份/纪律)、`config.yaml`(model=tc-code 走路由不碰订阅 OAuth;`terminal.cwd=/notebook`;
  `approvals=manual`)、`profile.yaml`、`distribution.yaml`。
- **专属 CC 配置**(`profiles/notebook-manager/claude-code/`):`.claude.json`(seed)+
  `.credentials.json`(symlink→共享 Max OAuth)+ `plugins/`(claude-obsidian,**不备份**,可重装)。
- **手的能力**:[claude-obsidian](https://github.com/AgriciDaniel/claude-obsidian) v1.9.2
  (15 skills + 3 agents + 4 commands;PARA/Zettelkasten/LYT 方法论模式;multi-writer safe)。

## 安装 / 恢复 claude-obsidian(卷丢了照此重装)

插件文件不进备份(可重装)。重装在容器里跑(shim 自动把 `CLAUDE_CONFIG_DIR` 指到本 profile):

```bash
sudo docker compose exec -e HERMES_HOME=/home/hermes/.hermes/profiles/notebook-manager hermes-agent \
  bash -c 'claude plugin marketplace add AgriciDaniel/claude-obsidian && \
           claude plugin install claude-obsidian@agricidaniel-claude-obsidian'
```

> 首次本仓是用宿主机 claude(同版本)装好、再把插件配置里的绝对路径从宿主机前缀
> (`…/one-creator/hermes-home`)改写成容器前缀(`/home/hermes/.hermes`)落地的——因为
> CC 的 `known_marketplaces.json`/`installed_plugins.json` **存的是绝对路径、且按它直接定位**
> (改成假路径会 `cache-miss`)。容器里重跑官方命令则自动写对路径,无需改写。

## 运行 & 验证

最可靠的运行路径是 **agent 容器里的独立进程**(干净 `HERMES_HOME`):

```bash
# 验证:插件已启用 + 手解析到本 profile 的配置
sudo docker compose exec -e HERMES_HOME=/home/hermes/.hermes/profiles/notebook-manager hermes-agent \
  claude plugin list                       # 应见 claude-obsidian … ✔ enabled

# 反证隔离:默认(共享)profile 里没有它
sudo docker compose exec hermes-agent claude plugin list

# 交互式 vault 初始化(选方法论 PARA/Zettelkasten/…):
sudo docker compose exec -it -e HERMES_HOME=/home/hermes/.hermes/profiles/notebook-manager \
  -w /notebook hermes-agent claude
#   会话里输入:  /wiki
```

## 已知边界

- **路径与容器绑定**:插件配置存绝对路径。上面用 agent 容器(`/home/hermes/.hermes`)。
  若将来要在 **webui 容器**(`/home/hermeswebui/.hermes`)里跑同一 profile,两条路径不同——
  届时在 webui 容器内重跑一次安装命令即可(各容器各自一份正确路径),或在 webui 镜像里加
  `/home/hermes → /home/hermeswebui` 软链统一前缀。
- **数据不出库**:claude-obsidian 默认本地文件操作;禁用任何把笔记外发到云的动作(隐私硬线)。
