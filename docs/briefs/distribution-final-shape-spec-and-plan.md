# `distribution/` 终态设计与分阶段退役方案

> **状态:设计已定,执行中。** distribution 彻底不再承担 agent 接口内容的编译/投影;命令、能力、
> 业务、资源全部由 `oc_app` 的 Contexture MCP 面 live 提供。distribution 收敛为**薄引导安装器 +
> 生命周期管理**。
>
> **上游对齐:**[`contexture-oc-app-target-architecture.md`](contexture-oc-app-target-architecture.md)、
> [`final-architecture-migration-cleanup-execution-plan.md`](final-architecture-migration-cleanup-execution-plan.md)、
> [`context-as-child-role-spec-and-plan.md`](context-as-child-role-spec-and-plan.md)(同期把 context 收进 oc_app)。

---

## 0. 决策与终态

1. **单一接口源 = `oc_app`。** 它是 Contexture 应用,live 提供 `tools / prompts / resources / 业务(team)`。
2. **入口命令 = Contexture `Prompt`。** `/do /next /ask /result /learn /project /work /brain /ocgoal` 声明成
   `oc_app` 的 `Prompt`(`opens` 一个 Role/Skill 节点),经 MCP prompt 面 live 下发。
3. **distribution 不再编译接口。** 退役 `profiles/`(AgentProfileRelease)、`entrypoints/specs`、
   `resolve/plan/render` 里的接口编译、`model/` 的 profile/entrypoint 解析。
4. **只留必须静态落地的引导物**,以可回滚的 owned-file 事务管理其生命周期。
5. **Codex 缺口**:Codex 暂不消费 MCP prompts(openai/codex #5059/#8342);**决定:什么都不做,等上游**。
   命令期间经 MCP tool 可达,不为它保留静态命令投影。CC / Cursor 已 live 支持;Hermes 是 OC 自有 provider。

### 终态职责(保留)
| 留下 | 为什么不能 live |
|---|---|
| `oc` CLI(install/join/sync/doctor/upgrade/leave/runner/run) | 引导入口本身 |
| MCP server 注册(`.mcp.json` / Codex config / Hermes provider) | 宿主须先有指针才能连 oc_app |
| 宿主原生 hooks(session/lifecycle) | 宿主本地配置,不走 MCP |
| project-context 锚文件(CLAUDE.md / AGENTS.md / SOUL.md) | 每项目一份静态规则 |
| owned-file 事务 · InstalledState · rollback · doctor · 对称 uninstall | 安全落地那几份配置 |
| runner 安装 | 独立 opaque component |
| bundle 只读分发 + admission 校验 | curl 远程装 + 完整性门 |

### 终态职责(退役)
- `profiles/`(team_projector / system_projector / profile_catalog / profile_release / AgentProfileRelease)
- `entrypoints/specs/*.md`(迁 oc_app Prompt)
- `resolve/plan/render` 中的接口编译;`model/resolved_profile.py`、`resolved_entrypoint.py`
- squad lifecycle(squad-sync / squad_gate / squad_runtime)
- 一切 `Brain` / `agent-profile` / `domain` / `roster` 概念与文案

## 1. 现状证据(带活锚点)

- 管线仍围绕两份 release 编译接口:`distribution/resolve/release_resolver.py:36` `resolve(profile_release, manifest_path, target_hand)`;planner/renderer 对 profile/entrypoint 深度耦合。
- **profiles 子系统已被 team 迁移打破**(死遗留):`distribution/profiles/profile_catalog.py:55` 抛
  `System Profile has missing Domain refs: ['oc-app://tool/team/get-role', …]`——team 已 Contexture 化,旧 ref 不存在;`selftest_profiles.py` 因此在基线即红。
- team 已自持声明:`oc_app/domains/team/public_api.py` 给读投影;不再有 `team/core` YAML。
- Contexture 原生支持 prompt 面:`contexture/core/mcp_interface/prompt.py:39` `class Prompt(opens, description, name, model_may_open)`;`contexture/server/surface/prompts.py`;`oc_app/app.py` 目前**未**传 prompts。
- 三宿主 `targets/*.yaml` 的 `mcp_registration` 均 native;能力词表里无 `mcp_prompt` 项(现设计把命令当静态 skill:`codex.yaml`/`hermes.yaml` 的 `entrypoint_discovery: emulated`)。

## 2. 分阶段退役方案

每阶段自带过闸;全程新旧并存,已绿测试保持绿或按新面更新。基线:distribution 7/8 绿(`selftest_profiles` 已红)。

### P0 — 死引用清理 + manifest 重指 oc_app
- 删 distribution 内 `Brain` / `agent-profile` / `domain` 文案与死引用;MCP manifest 来源明确为
  `.gen/oc-app-capability-manifest.v2.json`(oc_app 出),不再称 "Brain McpClientManifest"。
- **闸**:`grep` 无 Brain/agent-profile/domain 残留(README+代码);原 7 个绿 selftest 仍绿。

### P1 — 入口命令迁 Contexture Prompt(oc_app,加法)
- 在 `oc_app` 为每个入口声明 `Prompt`(`opens` 对应节点),`app.py` 传 `prompts=(...)`。
- **闸**:`compile_application(app)` 通过;`prompts/list` 含全部入口;oc_app 全量绿。

### P2 — 退役 profiles/ 子系统
- 删 `profiles/`(team_projector/system_projector/profile_catalog/profile_release/ops)、`.gen/profiles/`、
  `selftest_profiles.py`;从 build/resolve 去掉 AgentProfileRelease 输入。
- **闸**:install selftests(v2/native_install/uninstall)在**无 profile 输入**下仍绿(渲染面收敛)。

### P3 — 退役 entrypoints/ + 接口编译管线
- 删 `entrypoints/`、`model/resolved_*`;把 `resolve/plan/render` 收敛为**只处理引导集**
  (MCP 注册 + hooks + 规则文件);更新 `selftest_v2` / `selftest_native_install` 到引导面。
- **闸**:装出的 tree 只含引导物;apply/rollback/upgrade/uninstall 契约绿。

### P4 — targets 瘦身 + 退役 squad lifecycle
- `targets/*.yaml` 去掉 profile_/entrypoint_/operation_filter 等接口能力键,只留 mcp_registration/hooks/rules_file/roots/uninstall。
- 删 squad-sync/squad_gate/squad_runtime;更新 `selftest_squad_policy`。
- **闸**:targets 加载绿;安装/卸载契约绿。

### P5 — 重写 README + 重生派生物 + 终验
- README 改写为"薄引导安装器";重生 `.gen`;全量 selftest 绿。
- **闸**:distribution 全绿;oc_app 全绿;无死引用;README 锚点活。

## 3. 终态模块结构

```
distribution/
├── cli/            oc:install·join·sync·doctor·upgrade·leave·runner·run
├── targets/        每宿主引导描述符:mcp_registration·hooks·rules_file·roots·uninstall
├── bootstrap/      (resolve+plan+render 收敛)target 描述符 + oc_app MCP endpoint → 引导文件集
├── apply/          owned-file 事务·InstalledState·rollback·对称 uninstall
├── lifecycle/      宿主原生 hook adapter(CC/Codex),无 squad
├── package/+bundle/ deterministic 引导 bundle + 只读 HTTP + admission 校验
└── tests/          install/upgrade/tamper/rollback/uninstall 契约
```

**一句话**:distribution = 把宿主接到 oc_app 的 live Contexture 面,并以可回滚事务管理"无法 live 获得的静态引导物"在 CC·Codex·Hermes 上的安装生命周期(+ runner 安装、bundle 分发)。不拥有任何接口内容。

## 4. 执行进度(as-built,2026-08-24)

已完成并**推送 master**(`d39843cc`):
- **P0**:distribution/README 重指 oc_app capability manifest,删 "Brain McpClientManifest" 措辞;manifest 源确认已是 `.gen/oc-app-capability-manifest.v2.json`(功能本就正确)。
- **P1**:入口命令迁 **Contexture Prompt**——新增 `oc_app/workflows/`(`oc` 命令根 Role + 10 个命令 Skill,正文逐字迁自 `distribution/entrypoints/specs`;10 个 Prompt `opens` 之),`app.py` 传 `prompts=`。CC/Cursor/Hermes 可 live 消费,Codex 经 tool 可达。`compile_application` 通过、10 prompts 就位。

**当前状态**:oc_app 已是命令的单一源(Contexture Prompt 面 live);distribution 旧 `entrypoints/`+`profiles/` 管线暂与之并存(无害重复)。

### P2–P5 已完成(2026-08-24)
- **P2**:退役 `distribution/profiles/`(AgentProfileRelease、team_projector、system_projector、
  profile_catalog/release、ops)、`.gen/profiles/`(75 内容文件)、`selftest_profiles`。
- **P3**:退役 `entrypoints/`(正文已迁 oc_app Prompt)、`model/resolved_{profile,entrypoint}`;
  `resolve/plan/render/build` 收敛为引导-only(resolve 只取 oc-app MCP server;plan 无
  profiles/entrypoints/content/operation-filters;render 只出 `.mcp.json`/plugin/hooks/marketplace/installation-plan)。
- **P4**:`targets/*.yaml` 能力键收敛为 `{mcp_registration, lifecycle_bindings}`,`loader.CAPABILITIES`
  同步。squad hooks **保留**——它们是宿主原生 lifecycle(引导层),且 team 的 squad 仍是 live 数据。
- **P5**:README 重写为「引导安装器」;重生 `.gen/releases`;全量 distribution selftest 7/7 绿。

**Hermes fork 的落地(原 blocker,已解决并真机验证)**:Hermes 改为在 home 级
`config.overrides.yaml` 注册 oc-app,由 applier 合并进 `config.yaml`(保留用户 key、权威设
`mcp_servers`)。**`selftest_native_install` 用真 Hermes Docker 镜像跑 `apply.py --native-mode auto`,
`applied`/`noop` 通过**——即真机验证成立;CC 亦经真 Docker 校验。

**验证口径**:install 事务层 `apply.py`/`hermes_package_applier.py`/`uninstall.py` 的
回滚/篡改/升级/两阶段/卸载语义由 selftest 独立守住;仅更新"树里该有哪些引导文件"的内容断言。
