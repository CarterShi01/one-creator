# `distribution/` — Agent 接口的交付、安装与收敛

Distribution 消费 `oc_app` 出的目标无关 capability manifest：

```text
oc_app capability manifest (.gen/oc-app-capability-manifest.v2.json) + Distribution EntrypointSpec
  → resolve → plan → render → package → publish
  → install/apply → reconcile/sync → doctor/rollback
```

它不读取业务领域源码，不部署 oc_app/Storage 等内部服务，也不拥有 Runner 源码。

> **终态方向(执行中):**入口命令正迁往 `oc_app` 的 Contexture `Prompt` 面、业务(team)已由
> `oc_app` 的 Contexture 面 live 提供;distribution 收敛为**薄引导安装器**(MCP 注册 + hooks +
> 规则文件 + 安装事务)。详见
> [`../docs/briefs/distribution-final-shape-spec-and-plan.md`](../docs/briefs/distribution-final-shape-spec-and-plan.md)。
> 历史上的 `AgentProfileRelease` 与 "Brain" 概念随 `oc_app` 迁移退役。

## 目录

```text
cli/             curl 安装的 `oc`；join/sync/doctor/runner/run
targets/         CC/Codex/Hermes 细粒度 capability、project-context 与安装描述符
resolve/         跨 release join → ResolvedProfile + ResolvedEntrypoint
plan/            target policy → 无文件 bytes 的 InstallationPlan
render/          InstallationPlan → 带 bytes 的 target-native RenderedTree
package/         deterministic、repo-less bundle
apply/           owned-file transaction、InstalledState、rollback
entrypoints/     用户 workflow 正文 + 短发现描述 + logical requirements
lifecycle/       target-neutral policy + CC/Codex 薄 hook adapter
bundle/          只读 HTTP release route
tests/           package/install/upgrade/tamper/rollback 契约
```

`InstallationPlan` 是披露与安装语义的单一目标计划：记录 advertised/disclosed logical views、MCP
registration + per-view operation filter、lifecycle、native/emulated/unsupported conformance 与
health/rollback intent；它不含文件内容。只有 `RenderedTree` 可以出现目标路径和 bytes。每个 package
同时携带 plan digest 与 rendered-tree digest，避免 renderer 变化被误记成上游业务变化。

## 三个目标形态

- Claude Code：`.claude-plugin/plugin.json` + agents/skills/commands/hooks + `.mcp.json`；
- Codex：本地 marketplace + `.codex-plugin/plugin.json`，Profile/command 降级成 Skill，项目身份走 plugin hook；
- Hermes：native Provider profiles，入口 Skill 只安装一份并由 Profile 原生共享，用户 config/session/memory 分离。

当前 Codex/Hermes 可把 cold/base logical operation view 编译为原生 allowlist；Claude Code 复用原生 schema
defer，但精确 operation filter 与 human status 明确记录为 `unsupported`。三个目标的同会话
`session_refresh` 都仍是 `unsupported`，不会用静态配置冒充热刷新。

所有 target 都用 `~/.oc/installations/<target>/<scope>.json` 记录拥有的文件和 release。未知文件默认不动；
prepare 后先做目标原生注册/校验，成功才 commit，失败按 pending receipt 精确 rollback。

Claude Code 首次切换到 v2 时，`oc sync` 仅在检测到旧 Team projector 的
`~/.claude/oc/harness-version` ownership stamp 后，归档旧 commands、agents、hooks 和
对应 settings 字段。归档与迁移 receipt 保留在 Claude Code installation ledger 同目录；
原生校验失败会恢复文件和原始 settings，用户自有 hook/配置不参与迁移。

Runner 是 `runner/` 发布的独立 opaque component，只由 `oc runner install` 安装，不随基础 join 偷装。

```bash
python3 distribution/package/build_release.py
python3 distribution/tests/selftest_v2.py
```
