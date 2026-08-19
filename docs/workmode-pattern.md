---
doc: reference
title: "WorkMode 模式 —— 一只手的多状态,按 Hermes profile/role 隔离"
status: current
summary: "WorkMode 模式 —— 一只手的多状态,按 Hermes profile/role 隔离"
last_reconciled: "2026-07-03"
---

> 📌 **活参考(非现状权威)。** 仍在用的菜单 / 仍成立的机制参考;系统**现状**以 [`design/`](design/) 为准,历史调研在 [`research/`](research/)。

# WorkMode 模式 —— 一只手的多状态,按 Hermes profile/role 隔离

> 本质一句话:**WorkMode = 把"手的状态定位符"重定向到 per-profile 路径。**
> 它不是 Claude Code 专用的招,而是一条通用原理的实例。任何"有状态的手"
>(CC、Codex、做 PPT 的、做视频的……)都能套这套,区别只在"用哪根杠杆"。

历史相关:[role-capability-and-decision-records](research/role-capability-and-decision-records.md)(role/profile 怎么分)、
team/core/skills/oc-user-dimension.md 的"多项目组织:一个脑、N 个 workspace + 两层记忆"。

---

## 1. 问题:一只手有很多"工作模式"

同一只手(比如 Claude Code)在不同任务下应该是不同的"人":
- 写架构时用方法论 skill,写后端时用另一套,管笔记时用 claude-obsidian……
- 各模式有各自的 **配置 / 插件 / skill / MCP / 历史 / 甚至凭证**,**互不污染**。

我们要的就是这个 "WorkMode":**一只手 × N 个状态,按角色切换,落地为各自独立的实际配置。**

Hermes 的 **profile**(`hermes -p <role>`,各自 `$HERMES_HOME`)天然就是"角色的状态家"。
WorkMode = 让手的状态**跟着 profile 走**。

---

## 2. 本质:Hermes profile 给了你三根重定向杠杆

手的"状态"(config/凭证/历史)总归存在某处,而它**怎么找到那个某处**只有几种方式。
对应三根杠杆,从免费到要写一行 glue:

### 杠杆① HOME(免费、自动)
Hermes 的 terminal 子进程**已经**把 `HOME` 设成 per-profile
(`tools/environments/local.py` → `_sanitize_subprocess_env` 里 `sanitized["HOME"]=get_subprocess_home()`)。
→ **任何把状态写在 `$HOME/.xxx` 的手,零改动就已经按 profile 隔离了。**

### 杠杆② 专属 config 变量(shim)
当一只手有自己的"配置目录变量"(CC 的 `CLAUDE_CONFIG_DIR`、Codex 的 `CODEX_HOME`……),
用**一行 wrapper shim** 在 exec 时把它设成 `$HERMES_HOME/<手名>`。这就是 CC 现在的做法(见 §5)。

### 杠杆③ XDG 通配(可选,一次管一片)
一个 shim 设 `XDG_CONFIG_HOME` / `XDG_DATA_HOME` / `XDG_STATE_HOME = $HERMES_HOME/xdg`,
**一次性隔离所有遵守 XDG 的工具**。适合"一堆小 CLI 手"。

> 共同点:`$HERMES_HOME` 在 terminal 子进程里**已是 per-profile**(Hermes 注入),
> 所以三根杠杆派生出来的路径自动按角色分叉。glue 只是"把变量指过去"。

---

## 3. 按手类型套用(加新手时查这张表)

| 手的状态在哪 / 怎么定位 | 用哪根杠杆 | 例子 |
|---|---|---|
| 有专属 config-dir 变量 | **②shim 设那个变量** | CC=`CLAUDE_CONFIG_DIR`;Codex≈`CODEX_HOME`(装前确认变量名) |
| 只用 `$HOME/.xxx` 或遵守 XDG | **①啥都不做**(HOME 已 per-profile);或 ③XDG shim | 多数小 CLI |
| SaaS/云手(状态在账号里,本地无文件) | "配置"=**用哪份凭证/账号**,per-profile env/config 选 | 做 PPT(Gamma/Canva API)、做视频(API) |
| MCP / A2A 手(不是 CLI 二进制) | **per-profile `mcp.json`**(Hermes 原生,无需 shim) | 浏览器 MCP、远程手 |
| 无可重定位状态(写死绝对路径 / 单例 daemon) | 杠杆失效 → **独立进程/容器 per profile**(重) | 少见 |

**结论:绝大多数手要么靠 ① 白嫖、要么一行 ② shim 搞定;真需要"一手一容器"的极少。**

---

## 4. 两个策略点

### 4.1 共享 vs 独立凭证 —— 是选择,不是限制
- **共享**:把凭证文件做成 **symlink** 指向一份共享凭证 → 一个账号、多 role 共用。
  CC 就这么干:`profiles/<role>/claude-code/.credentials.json → ../../../claude-code/.credentials.json`
  (一次 Max OAuth 登录,所有 role 共享)。
- **独立**:放**真文件** → 每 profile 各自账号(如 NotebookManager 用账号 A、architect 用账号 B)。

### 4.2 哪些进 git 备份
跟 `hermes-home/.gitignore` 一致:**只备份可移植的"配置声明"**,不备份"可重装的产物"和密钥。
- ✅ 备份:`.claude.json`(记录装了哪些 plugin/skill/MCP → 可复现)、SOUL/config/profile/distribution。
- ❌ 不备份:`.credentials.json`(密钥)、插件实体文件 / 缓存 / 会话 / 状态 DB(大且可重装)。
- 丢了卷 → 按 .claude.json 重跑安装即可恢复。

---

## 5. 范例:Claude Code 的 WorkMode(已落地)

**shim(就地替换,登录/非登录 shell 都命中)** —— `infra/build/hermes-agent/Dockerfile` & `infra/build/hermes-webui/Dockerfile`:
```dockerfile
RUN set -eux; REAL="$(command -v claude)"; \
    mv "$REAL" "$REAL.real"; \
    printf '#!/usr/bin/env bash\nexec env CLAUDE_CONFIG_DIR="${HERMES_HOME:-$HOME/.hermes}/claude-code" "%s.real" "$@"\n' "$REAL" > "$REAL"; \
    chmod +x "$REAL"
```
> 为何"就地替换"而非 PATH 前插:Hermes terminal 可能用 `bash -l -c`(登录 shell,会重置 PATH,
> 见 `local.py:512`),PATH 前插的 `/opt/oc-bin` 会被绕过。把 shim 放到 `claude` 自己的路径
>(`/usr/local/bin`,登录/非登录 PATH 里都有)→ 任何 shell、任何 PATH 顺序都命中。

**每个 profile 的 CC 配置目录** —— `hermes-home/profiles/<role>/claude-code/`:
- `.claude.json`(从共享 seed 拷,各自演化:plugin/skill/MCP)— **进 git 备份**
- `.credentials.json` → symlink 共享 Max OAuth — **不备份**

**效果**:`hermes -p architect` 跑的手用 architect 的 CC 配置；`hermes -p researcher` 的手用
researcher 的。Notebook 编辑现由全局 `notebook-editor` capability + 显式 Vault 配置提供，不再靠一个
Notebook Project profile。相同二进制与订阅仍可按 role 分叉配置。

---

## 6. 加一只新手的 checklist

1. **问三句**:它有 config 变量吗?→ 没有的话只用 HOME 吗?→ 凭证共享还是独立?
   (查 §3 表定杠杆)
2. **路径约定**:`hermes-home/profiles/<role>/<hand>/`(`claude-code/`、`codex/`、`canva/`……)。
3. **若走 ②shim**:在对应 Dockerfile 加一行就地替换 shim,设它的 config 变量 = `$HERMES_HOME/<hand>`。
4. **凭证**:共享就 symlink、独立就放真文件;`.gitignore` 里**只放配置声明、排除密钥与产物**(§4.2)。
5. **装内容**:用手自己的原生机制装(CC 用 `claude plugin …`;别手搓配置 schema)。
6. **验证**:以该 profile 的 `$HERMES_HOME` 跑一次,确认手命中了它自己的配置目录。

> 全程 glue-only:复用"手的原生配置机制 + Hermes 原生 profile/HOME",自研只有那一行 shim。
