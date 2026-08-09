---
doc: design
title: "每项目之家 — 脑侧 hermes-home/projects/<slug>/ 权威 + .oc/ slug 锚 + 手侧物化"
status: current
summary: "每项目资产统一中心化:脑侧 hermes-home/projects/<slug>/ 持【这只手的本地绑定 + squad + WorkItem 导出】,项目侧只留免 git 的 .oc/ slug 锚,手侧是可弃物化;⚠️ ADR 0069 把项目声明拆出到 project/core(单向下行、声明字段永不写回),ADR 0098 把项目记忆搬进中心 Memory —— 这里已不再是项目的唯一真相"
adrs: ["0098", "0097", "0069", "0041", "0040", "0039", "0004", "0021", "0005", "0038"]
last_reconciled: "2026-08-08"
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
① 脑侧 — hermes-home/projects/<slug>/          **物化落点**,不是全部真相(见下方 ⚠️)
     project.yaml   这只手对该项目的本地绑定:local_workdir · substrate · remote ·
                    git_remote · remote_host · note(私域备注,永不出境)
     squad.yaml  ★  本项目开了哪些角色/能力(enable/disable 的真相;ADR 0039)
     workitems/     WorkItem 的写时导出(备份格式,不是 authority;ADR 0097)

② 项目侧锚点 — <项目目录>/.oc/                  只放 slug 指针;纯文件、免 git、跨机无关
     .oc/project    一行 = slug(本地/远程统一的唯一锚)

③ 手侧 — ~/.claude/… 或平台原生位             可弃,从脑刷新,不是真相
     SessionStart/启动前:读 .oc/ 拿 slug → brain-mcp 按 slug 拉 squad → 刷新本地 squad 缓存
     CC:全加载(角色都在)+ PreToolUse 门按缓存放行;Codex:adapter 只装 squad 的 .toml(详见 command-surface §4)
```

> ⚠️ **本章写于 ADR 0069 分层之前,①"唯一真相"那句已被两处改写,读的时候要带上:**
>
> 1. **ADR 0069 把项目拆成两层**:**声明层**(权威、慢变、人写)是 repo 里的
>    `project/core/<slug>.yaml`,经 `gen-projects-view.py` 编成 `project/.gen/projects.v1.json`,
>    持 `title · category · description · division · exposure · board`;
>    `hermes-home/projects/<slug>/project.yaml` 降为**每只手一份的物化落点**,只持本地绑定。
>    **方向单向**:声明 → 物化,声明字段永不写回(`projects_registry.write()` 的 `_DECL_ONLY` 剥离),
>    否则两层各採一份又回到漂移。
> 2. **ADR 0098 把项目正文搬进中心 Memory**:`projects/<slug>/memory.md` 与
>    `{docs,notes,resources}/` 已迁到 `<HERMES_HOME>/memory/<project>/`,见
>    [`memory-plane.md`](memory-plane.md)。这里不再有项目记忆。

## 2. 脑侧:`hermes-home/projects/<slug>/`

每个项目 = 一个目录,是脑侧关于这个项目的**中心记录(本地 + 远程全集)**,随 hermes-home 版本控制 → oc-brain-bus(私有)自动备份。

| 文件 | 内容 | 谁读 / 怎么读 |
|---|---|---|
| `project.yaml` | **这只手的本地绑定**:`local_workdir` · `substrate` · `remote` · `git_remote` · `remote_host` · `note` | `projects_registry.py`。同一项目在 Hermes 容器里是 `/workspace/x`、在 Windows 上是 D 盘某目录 —— **故它们是物化产物,不是项目属性** |
| `squad.yaml` ★ | 本项目 enable 了哪些角色 + 能力(运行态,**不进 as-code `roster.yaml`**) | brain-mcp `squad_get/set`,**按 slug**;手物化时读 |
| `workitems/*.yaml` | WorkItem 的写时导出 | **只出不进** —— 是备份格式与回滚路径,任何逻辑读它都是 bug([`storage-plane.md`](storage-plane.md) I-3) |

**两个读语义别混**(`projects_registry`):

- `read(slug)` = 该项目**在这只手上物化了没有**(没物化 → `None`)。`projects_sync` 靠它判要不要 seed,语义不能变;物化了则叠上声明,**声明优先**。
- `list_all()` = **名册全集** = 物化 ∪ 声明。声明了但本手未物化的项目仍算数 —— ADR 0069 按需物化:**哪些手物化了 = 该项目的参与面**。

依赖刻意极薄(只 stdlib,不引 pyyaml):它只读编好的 `project/.gen/projects.v1.json`。

> **本地 vs 远程**:本地项目 `local_workdir` = 真 clone、`remote:false`(webui workspace 下拉也列);远程项目 `remote:true`、`local_workdir` = 薄壳(`projects_sync.py` 建,内含 `.oc/` 锚 + `REMOTE-PROJECT.md`),真执行在远端、脑侧记录/记忆/squad 仍在这里。`projects/` = 全集 ⊇ webui workspace。

## 3. 三个记忆/上下文维度别混(决定住哪)

| 维度 | 文件 | 谁读 / 怎么读 |
|---|---|---|
| profile(全局/学习型) | `memories/MEMORY.md`、`USER.md` | 原生 MemoryManager,每轮注入。**ADR 0021 红线:谁都不碰** |
| 项目静态上下文 | repo 里 `AGENTS.md`/`.hermes.md`/`CLAUDE.md` | 原生 `build_context_files_prompt(cwd)` 从工作目录读 —— 留 repo、随 git(项目是 git 时) |
| **项目维度记忆** | **`<HERMES_HOME>/memory/<project>/`**(中心 Memory,tier3) | brain-mcp memory 域,可见性走 `project.members`。⚠️ ADR 0098 起**不再**在 `projects/<slug>/memory.md` |
| **squad** | `projects/<slug>/squad.yaml` | brain-mcp **按 slug** —— 跨机/远程也覆盖,不依赖项目 git |

## 4. 项目侧锚点:`.oc/`(免 git slug 锚)

项目侧只需回答"我在哪个项目"(slug),好让手知道去脑里取哪条记录 —— 这只需一个**一行 slug 指针**,**不需要项目是 git 仓库**。

- **统一写法**:本地 repo 单行文件 + 远程壳锚 → 归并为 **`.oc/project`**(本地/远程同款)。`.oc/` 已在远程壳存在,扩成通用约定。
- **解析优先级**(ADR 0004 不变):中心 registry > `.oc/` 锚 > remote > basename;只是把锚的物理写法统一。
- **`.oc/` 放:slug 锚 + 可弃本地缓存**(`squad.json` / `team.json` / `gate.json`(板活卡 TTL)/ `board-seen.json`(板轮询 dedup),从脑物化或手运行时累积、永不权威;ADR 0041)。**所有 per-project 缓存收一处**(原散在手 `$HOME` 根的 `~/.oc-gate-*`/`~/.oc-board-seen-*` 迁入 `.oc/`;手全局戳 `harness-version`/`reflux-nudge-ts` 无所属项目 → 留 CC 配置目录 `~/.claude/oc/`)。**不放需 travel 的 truth** —— 权威 squad/记忆仍在脑侧 `projects/<slug>/`;`.oc/` 缓存只是本地投影/运行态,丢了从脑重生成或重新累积。这不违反"不押 travel truth":缓存不 travel、不权威。

## 5. 手侧物化 + 恢复

- **SessionStart**(复用 `oc-equip-init` 系钩子):读 `.oc/` 拿 slug(纯本地、无网络)→ brain-mcp 按 slug 拉 squad → 物化到平台原生可见位(CC=`~/.claude/agents`/`skills`/`.mcp`;Codex=`AGENTS.md`/… 各 adapter)。
- **session 断 / 手重启 / 换机都能恢复**:真相在脑、按 slug 一拉就回(相对 session-local 状态"断了即丢"的根本改进)。
- **双保险**:手侧上次物化副本是落盘文件,session 断了本就还在;脑拉只是重新对齐。
- **降级**:恢复依赖脑可达(brain-mcp);脑暂不可达 → 用落盘副本继续干、等脑回来对齐,**不裸奔**(应提示"未与脑对齐")。

## 6. 不变式
- **运行态真相在脑(按 slug)**:手侧 `~/.claude/…` 是可弃物化,不当真相源回读/回写。
  **但声明态真相在 repo**(`project/core/`,ADR 0069),脑侧只是它的物化落点 —— 两层别合并。
- **`.oc/` = 锚 + 可弃缓存(ADR 0041)**:slug 锚 + 脑物化的 `squad.json`/`team.json` 缓存(**永不权威**,丢了从脑重生成,门/咨询优先读它、兜底旧路径);不放需 travel 的 truth(真相在脑,按 slug)。
- **squad 是运行态、不进 `roster.yaml`**:roster = 队伍池子真相(谁存在 + 描述);squad = 这项目开了谁(脑侧、按 slug)。
- **跨机一律经 brain-mcp**:不假设手能直读脑侧文件系统。
- **webui 项目下拉 = squad scope**:named profile 只见它被 enable 进的项目(§7);default 见全部。

## 7. webui 项目下拉 = registry × squad 的 scope-aware 物化(ADR 0040 续)

webui chat 的「项目下拉」按 profile **项目粒度 scope**,不是全员共享一份:

- **default profile** → 全局 `webui/workspaces.json` = **全部项目**(founder 全菜单)。
- **named profile P**(team-builder / ruthless-vc / dev …)→ `profiles/<P>/webui_state/workspaces.json` =
  **它被 enable 进的项目 squad**(`{slug : P ∈ squad(slug).profiles}` + Home 兜底)。
  → ruthless-vc(只在 idea-factory squad)只见 idea-factory;空 squad 角色只见 Home;team-builder/oc-revolution seed 进 one-creator。

**唯一物化器** `brain-mcp/domains/project/projects_sync.py:materialize_views()`:从 `registry × squad` **重建**(不 merge)→ 写全局 + 每个 named profile 的 scoped 视图。要点:
- **写实文件,不用软链**:旧绝对软链在多容器(webui=`/home/hermeswebui` · agent=`/home/hermes` · 宿主)间 dangling;实文件经 hermes-home host bind 共享,条目里的容器路径(`/workspace/*`)由 webui 容器解析,**运行位置无关**。
- **从 registry 重建** → 自动清非注册表残留(测试污染、已删项目)。
- **三触发**:① `oc-init` 接入项目 ② `install-team` ③ **`squad_set`(`/team enable·disable`)in-process 即时重物化**。
- **实时**:webui `/api/workspaces` 每请求现读 `workspaces.json`(无模块缓存)→ 重物化即反映、**无需重启 webui**(但 squad_set 触发的**代码**改动需 brain-mcp 重启才 load)。
- 取代旧 `project-workspace-shared.sh`(全员软链 / 无 scope / 跨容器 dangling)—— 已退役成重定向 shim。

## 维护 / 证据
- 加/改项目:编辑 `<slug>/project.yaml`(或经 brain-mcp)。
- 同步 webui 项目视图(下拉):`python3 brain-mcp/domains/project/projects_sync.py`(= `materialize_views`,§7);`/team enable·disable` 自动触发(brain-mcp restart 后 live)。旧 `project-workspace-shared.sh` 已退役。
- 备份:整个 `projects/` 随 hermes-home → oc-brain-bus。
- 代码:`hermes-home/projects/README.md`(操作 how-to)· `brain-mcp/domains/project/project.py`(slug 解析)· `brain-mcp/domains/project/projects_registry.py`(身份)· `brain-mcp/domains/project/projects_sync.py`(远程壳 + `materialize_views` 视图物化,§7)· `brain-mcp/app/squad_api.py`(squad 读写 + 视图触发)· `brain-mcp/tests/selftest_projects.py`(materialize scope 用例)。
