---
doc: design
title: "接入 / 初始化 — oc-init 锚驱动的项目接入 + 机器前置惰性确保"
status: current
adrs: ["0113", "0112", "0110", "0061", "0040", "0039", "0038", "0007", "0004", "0094"]
last_reconciled: "2026-08-11"
---

# 接入 / 初始化(oc-init)

> **状态:本章 §1–§5 是目标态设计(锚驱动);§6 是当前实现(软隔离)及与目标的差距。**
> 当前代码以"board 可达 + slug 启发式 + fail-silent"凑出软隔离,**不是**锚驱动,**不保证**对非 OC 项目零污染(实证见 §6)。本章定的目标 = 把判据收敛到"锚存在",让"没锚 = 硬静默、零污染"成为**保证**。
> 行为以代码为准;决策史 ADR 0039(每项目资产中心化 + `.oc/` 锚)、0038(命令面/squad)、0007(平台投影)。配套:[per-project-home](per-project-home.md)(资产住哪)、[platform-projection](platform-projection.md)(投影机制)、[command-surface](command-surface.md)(/team·/work)。

## 1. 一句话 + 第一性

**接入 = 在一个项目目录里跑一次 `oc-init`,这个项目就永久接入 OC 大脑;没跑过(没锚)的目录,OC 完全静默,像原生 CC。**

为什么这么切(从第一性):机器级物化(全加载 agents / 命令 / hooks / 注册脑)往 `~/.claude/`(每机共享)写的那堆东西,**单独存在毫无用处** —— 没有任何项目接入时,门把一切 gate 掉 = 就当没 team。它是**纯粹由 repo 声明决定的幂等投影**,谁触发都行、跑几次都一样。所以不该有一个"产出为零的机器级接入步骤";机器级应**溶解**成接入的惰性前置 + 一个显式的声明刷新动词。

> **按动词切,不按层切。** "机器级 / 项目级"是两个粒度,但作为**用户动词**只需要两个:**接入**(日常)与**刷新**(维护)。

## 2. 两个动词

| 动词 | 在哪跑 | 干什么 | 频率 |
|---|---|---|---|
| **`oc-init`**(接入) | **项目目录内** | ① 惰性确保机器前置(缺了才铺:命令 / 全加载 agents / hooks / 注册脑,§5)② 做项目级接入(建锚 + registry 记录 + scaffold squad + 建 board + webui 同步,§4) | 每项目一次,永久生效 |
| **`oc-init --fresh`(别名 `--refresh`)**(刷新) | 任意(机器级) | 声明变了(roster 加角色 / 命令改 / hooks 改)→ 重 pull + 重投影全局面(命令 / agents / hooks) | 维护时 |

- **首次在一台机跑 `oc-init`**:顺手把共享前置(命令/agents/hooks/脑注册)铺了 —— 像 `git init` 首次帮你建全局配置、`npm` 首次建 cache,**没人单独跑"装工具的全局配置"那一步**。
- **之后接别的项目**:前置已在 → 跳过(幂等),只加该项目的项目级东西。
- **N 项目 / 1 机 / 1 claude**(常态):共享面铺一次,后续项目复用 —— 项目级接入**顺带达成**机器级效果,无需单列。

## 3. 锚 = 唯一 opt-in 真相(隔离的判据)

**`.oc/project`(一行 slug)是"这个项目用不用 OC"的唯一真相。** 一切 per-project 门(hooks 激活 / 路由 squad / 命令面)都**只认锚**:

- **有锚** → 接入:hooks 激活、按 slug 取 squad、命令面可用。
- **没锚** → 硬静默:hooks 立即退出(不解析 slug、不查脑、不注入)、OC 角色一律 deny。**= 行为上等于原生 CC,零干扰。**(命令 `/team` 等仍全局列出,但**惰性** —— 不主动敲就不动;创始人定:不纳门。)

这取代当前"board 可达 + slug 启发式(basename/git-remote)"的软判据(§6),消除两类漏:撞名误激活、`.oc/project` 漂移。(命令全局可见但惰性,**不视为漏** —— 创始人定:不纳门。)

> **判据收敛到锚的代价**:多一个"建锚"的显式动作(= `oc-init`)。换来的是**确定性隔离** —— 没锚就是没接入,不靠目录名碰巧不撞、不靠脑碰巧不可达。符合 OC 的 as-code 纪律(声明即真相)。

## 4. `oc-init`(接入)做的项目级动作

| 动作 | 落点 | 现状 |
|---|---|---|
| 建 `.oc/project` 锚(一行 slug) | 项目目录 `.oc/project`(免 git,gitignore) | ✅ `oc-init`:slug = arg 或 basename + 回显确认 |
| **T1 地板:本地 git**(ADR 0061 ⑨) | 项目目录 `.git/`(免托管) | ✅ `oc-init` 1b:无 .git 惰性 `git init`(文档退役"历史在 git"依赖它) |
| **records 文档标准**(两面一协议,ADR 0061 ⑧) | 项目 `docs/adr/`(schema×6:adr/design-doc/research-doc/product-doc/ops-doc/work-doc + scripts×5 + 单期档模板;⚠️ 旧 `context-registry.yaml` 与 `genres.yaml` 已随 ADR 0100 M6 退役,`install-context.sh` 现在**主动 `rm -f` 清掉安装残留**)+ CI(strict 默认 0) | ✅ `oc-init` 1c 调 `context/materialize/install/install-context.sh`(幂等;docs/work 不预铺,write-spec 按需建) |
| 建/确认 registry 记录 | Storage `project.registry`(slug·local_workdir·remote 等运行绑定) | ✅ `oc-init` 调 `projects_registry.py ensure`(幂等;Storage 激活前仅保留 legacy fallback) |
| 执行空间 | Storage `work.unit` 中的 Backlog | 按 WorkItem 创建,不在 onboarding 时预造空板 |
| **不预建** squad | —(选 B:缺=空=没 team) | `/team enable` 首次写 `squad.yaml`;接入不碰(摩擦驱动、按需开) |
| 同步 webui workspace | 脑侧 `projects_sync.py`(壳 + workspaces.json 软链) | ✅ `oc-init` 调之(非阻断;容器内最全) |

## 5. 机器前置(惰性确保,非独立步骤)

前置分两类性质,接入时**缺了才做**:

| 类 | 内容 | 性质 / 怎么确保 |
|---|---|---|
| **(a) 声明投影** | 5 命令 + 全加载 agents(`agents/`+`agents-library/`)+ hooks | 纯 repo 声明的幂等投影,与项目/机器身份无关 → 缺了就 `team/materialize/compile/dispatch.sh <平台> --apply`(`cc/apply.sh`);跑几次都一样。`--fresh(别名 --refresh)` 显式重投影同一件事。 |
| **(b) 机器身份** | 注册 brain-mcp(座舱 :8932 / 打工 :8930)、claude 登录 | 一次性:脑注册**按默认**(同机=座舱、远程=打工)+ `OC_BRAIN_PORT` 覆盖,注册过即 no-op;登录永远交互一次(脚本只提示,**绝不拷他人 creds = 封号线**,见 [[oauth-haiku-shim-caused-account-ban]])。 |

→ (a) 不需要独立步骤(惰性投影 / `--fresh(别名 --refresh)`);(b) 用默认+flag+幂等 no-op 消化。机器级就此不再是用户面的"接入步骤"。

> 🚧 **计划中(ADR 0094):手侧 runner 随 bundle 无条件铺开,但默认关。**
> `oc run`(pull runner)会作为 (a) 类声明投影的一部分落到 `~/.oc/runner/`,
> 并写一份 `enabled: false` 的 `~/.oc/runner.yaml`。**接入流程不因此多一步** ——
> 判据是「一个默认关闭的组件不该增加接入步数;装了没开与没装,对用户是同一种体验」。
> 决策见 [ADR 0094](../adr/0094-runner-acp-first-kanban-glue.md),
> 实施见 [`ocgo-runner-spec-and-plan.md`](../briefs/ocgo-runner-spec-and-plan.md)。
> **未实现之前别按"已经装上了"来推理。**

## 6. 当前实现 vs 目标(诚实差距)

> **进度(`work/oc-dogfood-polish`)**:**路由 / hooks 两面已锚驱动**(✅),`oc_project.py` 唯一判据,撞名漏 + `.oc/project` 漂移已修;**旧 `.oc-project` 已全仓删除**(不再兼容读);**`oc-init` 两动词已实现**(§2:接入 + `--fresh`)。仅 **commands 面仍裸露**(待,§8①)。测试:`selftest_oc_gate` 11/11 · `selftest_squad_sync` 11/11 · 脑侧 `selftest_project` 27/27 · `selftest_squad` 9/9。

原始软隔离的三面(读码实证)及修复状态:

| 面 | 现状机制 | 漏洞 | 证据 |
|---|---|---|---|
| **路由 / agents** | 全加载所有 OC 角色进注册表;`squad_gate.py`(PreToolUse)对 OC 角色查 slug 的 squad 缓存,选 B 无缓存→deny;非 OC/内置 agent 放行 | ~~隔离键 = resolved slug(…>git-remote>basename),非锚 → 撞名漏别人 squad~~ → **✅ 已修**:`_slug` 改用 `oc_project.oc_slug`(只认锚/env,**去 git-remote/basename 回落**),撞名目录 slug="" → 选 B deny | `hooks/lib/squad_gate.py`(`_slug`→`oc_project`) |
| **hooks** | 机器全局每 session fire;各 hook 过 `oc-gate.py`(gate-B)自我静默 | ~~判据=board 可达(非锚)撞名误激活;只读旧 `.oc-project` 漂移~~ → **✅ 已修**:`main` 先 `oc_slug` 没锚即 exit 1(不查脑);广播模式锚在即激活;只读 `.oc/project`(旧 `.oc-project` 已退役不读) | `hooks/lib/oc-gate.py`(`main`→`oc_project`) |
| **commands** | `~/.claude/commands/` 全局 `.md`(`/team`·`/work`·`/learn`·`/brain`) | ✅ **接受不纳门**(创始人定):全局可见但**惰性**,不主动敲无干扰 | `cc/apply.sh`(按 surfaces 装命令) |

**唯一判据 `oc_project.py`**:`oc_slug` = `OC_PROJECT` env > `.oc/project` 锚 > `""`;**不回落 git-remote/basename**(那留给脑侧 `project.py` 的 registry 解析,不是手侧 opt-in)。两门 + `squad-sync`(写路径)共用 → "一个判据"。旧 `.oc-project` 已全仓退役。
**仍待**:无(commands 不纳门 = 创始人定:命令惰性、不主动敲无干扰)。

## 7. 不变式(防漂移)

- **锚是唯一 opt-in 真相**:没 `.oc/project` 锚 = 该目录 OC 硬静默(hooks 退出 / OC 角色 deny;命令全局可见但**惰性**、不主动敲无干扰),与目录名、脑可达性无关。
- **机器前置是惰性投影**:由 repo 声明决定、幂等;`oc-init` 缺了才补、`oc-init --fresh` 显式重投影;**不是**独立接入步骤。
- **接入只建空 squad**:开角色归 `/team enable`(command-surface §2),不在接入写死。
- **真相在中心(按 slug)**:项目级 registry/squad/memory/work unit 由各业务域拥有、Storage 托管;手侧 `~/.claude/…` 可弃物化。
- **唯一锚 `.oc/project`**:全部门只认它;旧扁平 `.oc-project` 已**全仓退役、不再读**(消除歧义)。

## 8. 代码锚点 + 待决 / 证据

- 入口:`team/materialize/install/oc-init.sh`(✅ 两动词:`oc-init [slug]` 接入 / `oc-init --fresh(别名 --refresh)` 刷 env)· `team/materialize/compile/dispatch.sh`(`--apply` 派发到 `materialize/compile/<平台>/apply.sh`)。
- 物化:`team/materialize/compile/cc/apply.sh`(全加载 + 命令 + hooks + 注册脑)。
- 门:`oc-gate.py`(hook 激活门)· `squad_gate.py`(路由门)· `squad-sync.py`(enable/disable 写路径)—— 全锚驱动,共用 `oc_project.py`。
- 项目资产:`brain-mcp/domains/project/{projects_registry,projects_sync,project}.py` + `brain-mcp/app/squad_api.py`(per-project-home §维护)。
- **已落(`work/oc-dogfood-polish`)**:`oc_project.py` 唯一判据;`squad_gate`/`oc-gate`/`squad-sync` 判据改锚;修 `.oc/project` 漂移 + 撞名漏;**全仓删旧 `.oc-project`**(脑侧 `project.py` + 手侧门/`squad-sync` 统一锚;`projects_registry.py` 加 `ensure` CLI);`oc-init.sh` 两动词重构(basename 默认 + 回显确认 + ensure registry/board + `--fresh` + `OC_INIT_NO_APPLY`);迁移补锚(one-creator/monge-ai/idea-factory)。测试:`selftest_oc_gate` 11/11 · `selftest_squad_sync` 11/11 · 脑侧 `selftest_project` 27/27 · `selftest_squad` 9/9。**部署需 `oc-init --fresh`(或 `team/materialize/compile/dispatch.sh cc --apply`)重物化到 `~/.claude`;该分支当时只改 repo 源。**
- **commands 不纳门(创始人定)**:CC 的 slash 命令全局可见但惰性,不主动敲无干扰 → 接受现状,不做 per-project 门。
- **webui 项目下拉物化**(ADR 0040 续):`projects_sync.py:materialize_views()` = registry × squad → 全局 + per-profile scoped 视图(实文件,三触发含 squad_set 实时)。详见 [per-project-home §7](per-project-home.md)。
- **ADR**:✅ [`ADR 0040`](../adr/0040-anchor-driven-onboarding-and-oc-init-two-verb.md)(accepted,`design_refs: [onboarding, per-project-home]`,双向 provenance 成立)。
- **待决**:无(本线已闭合)。
