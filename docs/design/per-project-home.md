---
doc: design
title: "每项目之家 — 脑侧 hermes-home/projects/<slug>/ 权威 + .oc/ slug 锚 + 手侧物化"
adrs: ["0039", "0004", "0021", "0005", "0038"]
last_reconciled: "2026-06-22"
---

# 每项目之家

> 当前状态(squad 一节为目标态,按 ADR 0039 落地)。
> "每项目资产"(身份 / 项目记忆 / squad)统一一个中心化模式:**脑持有真相(按 slug)· 手只物化 · 项目侧只留一个免 git 的 slug 锚**。
> 沿用 `memory.md` 已验证的范式(脑侧按 slug 存、手经 brain-mcp 取),它天然扛**手与脑不同机** + **项目非 git**。决策史见 ADR 0039;行为以代码为准。

## 0. 为什么中心化(两个硬约束)

- **执行手与 OC 脑不一定同机**(如 Codex 在 Windows、脑在 Ubuntu)→ 手**读不到**脑机上的 `hermes-home/projects/<slug>/` 文件,只能经 **brain-mcp 按 slug** 取。
- **执行手管理的项目不一定是 git 仓库** → "随项目 git travel"(repo `.claude/` / commit)**不成立**;持久/travel 必须脱离项目自身的 git。

→ 真相放**脑侧**(随 hermes-home 自己的 git 备份到 notebook,与项目是否 git 无关),手只做**可弃物化**,项目侧只留**免 git 的 slug 锚**。

## 1. 三层职责

```
① 脑侧权威 — hermes-home/projects/<slug>/      唯一真相;随 hermes-home 自身 git 备份(不碰项目 git)
     project.yaml   身份(slug · board · local_workdir · remote 标志 · git_remote/remote_host)
     memory.md      项目维度记忆(brain-mcp 按 slug 读写;补原生只有全局 MEMORY/USER 的缺口)
     squad.yaml  ★  本项目开了哪些角色/能力(enable/disable 的真相;ADR 0039,目标态)

② 项目侧锚点 — <项目目录>/.oc/                  只放 slug 指针;纯文件、免 git、跨机无关
     .oc/project    一行 = slug(本地/远程统一;吸收旧 .oc-project 文件 + 远程壳 .oc/project.yaml)

③ 手侧 — ~/.claude/… 或平台原生位             可弃,从脑刷新,不是真相
     SessionStart/启动前:读 .oc/ 拿 slug → brain-mcp 按 slug 拉 squad → 刷新本地 squad 缓存
     CC:全加载(角色都在)+ PreToolUse 门按缓存放行;Codex:adapter 只装 squad 的 .toml(详见 command-surface §4)
```

## 2. 脑侧:`hermes-home/projects/<slug>/`

每个项目 = 一个目录,是脑侧关于这个项目的**中心记录(本地 + 远程全集)**,随 hermes-home 版本控制 → one-creator-notebook(私有)自动备份。

| 文件 | 内容 | 谁读 / 怎么读 |
|---|---|---|
| `project.yaml` | 身份:`slug`(=board)· `local_workdir` 本地句柄 · `remote` 标志 · `git_remote`/`remote_host` | `projects_registry.py`;`.oc-project` 单行 marker 已迁入此,身份从此中心化 |
| `memory.md` | 项目维度记忆 | brain-mcp memory_tools,**按 slug**(远程也覆盖) |
| `squad.yaml` ★ | 本项目 enable 了哪些角色 + 能力(运行态,**不进 as-code `roster.yaml`**) | brain-mcp `squad_get/set`,**按 slug**;手物化时读 |

> **本地 vs 远程**:本地项目 `local_workdir` = 真 clone、`remote:false`(webui workspace 下拉也列);远程项目 `remote:true`、`local_workdir` = 薄壳(`projects_sync.py` 建,内含 `.oc/` 锚 + `REMOTE-PROJECT.md`),真执行在远端、脑侧记录/记忆/squad 仍在这里。`projects/` = 全集 ⊇ webui workspace。

## 3. 三个记忆/上下文维度别混(决定住哪)

| 维度 | 文件 | 谁读 / 怎么读 |
|---|---|---|
| profile(全局/学习型) | `memories/MEMORY.md`、`USER.md` | 原生 MemoryManager,每轮注入 |
| 项目静态上下文 | repo 里 `AGENTS.md`/`.hermes.md`/`CLAUDE.md` | 原生 `build_context_files_prompt(cwd)` 从工作目录读 —— 留 repo、随 git(项目是 git 时) |
| **项目维度记忆 + squad** | **`projects/<slug>/memory.md` · `squad.yaml`** | brain-mcp **按 slug** —— 中心化,跨机/远程也覆盖,不依赖项目 git |

## 4. 项目侧锚点:`.oc/`(免 git slug 锚)

项目侧只需回答"我在哪个项目"(slug),好让手知道去脑里取哪条记录 —— 这只需一个**一行 slug 指针**,**不需要项目是 git 仓库**。

- **统一写法**:旧 `.oc-project`(repo 单行文件)+ 远程壳 `.oc/project.yaml`(另一套)→ 归并为 **`.oc/project`**(本地/远程同款)。`.oc/` 已在远程壳存在,扩成通用约定。
- **解析优先级**(ADR 0004 不变):中心 registry > `.oc/` 锚 > remote > basename;只是把锚的物理写法统一。
- **`.oc/` 只放 slug 锚**,不放 squad/memory/任何需 travel 的状态(避免押在可能非 git 的项目目录上)。

## 5. 手侧物化 + 恢复

- **SessionStart**(复用 `oc-equip-init` 系钩子):读 `.oc/` 拿 slug(纯本地、无网络)→ brain-mcp 按 slug 拉 squad → 物化到平台原生可见位(CC=`~/.claude/agents`/`skills`/`.mcp`;Codex=`AGENTS.md`/… 各 adapter)。
- **session 断 / 手重启 / 换机都能恢复**:真相在脑、按 slug 一拉就回(相对 session-local 状态"断了即丢"的根本改进)。
- **双保险**:手侧上次物化副本是落盘文件,session 断了本就还在;脑拉只是重新对齐。
- **降级**:恢复依赖脑可达(brain-mcp);脑暂不可达 → 用落盘副本继续干、等脑回来对齐,**不裸奔**(应提示"未与脑对齐")。

## 6. 不变式
- **真相只在脑(按 slug)**:手侧 `~/.claude/…` 是可弃物化,不当真相源回读/回写。
- **`.oc/` 只放 slug 锚**:不放需 travel 的状态。
- **squad 是运行态、不进 `roster.yaml`**:roster = 队伍池子真相(谁存在 + 描述);squad = 这项目开了谁(脑侧、按 slug)。
- **跨机一律经 brain-mcp**:不假设手能直读脑侧文件系统。

## 维护 / 证据
- 加/改项目:编辑 `<slug>/project.yaml`(或经 brain-mcp)。
- 同步 webui workspace(建壳 + workspaces.json):容器内 `python3 brain-mcp/projects_sync.py` → `team/scripts/project-workspace-shared.sh` 软链。
- 备份:整个 `projects/` 随 hermes-home → one-creator-notebook。
- 代码:`hermes-home/projects/README.md`(操作 how-to)· `brain-mcp/project.py`(slug 解析)· `brain-mcp/projects_registry.py`(身份)· `brain-mcp/projects_sync.py`(远程壳/`.oc/`)· squad 读写意图(ADR 0039 落地)。
