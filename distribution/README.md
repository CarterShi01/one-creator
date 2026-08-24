# `distribution/` — 把宿主接到 oc_app 的引导安装器

`oc_app` 是 Contexture 业务应用,通过 MCP **live 提供**整套 agent 接口——tools、prompts
(命令入口)、resources、业务(team);连接器经 oc_app 的网关代理。因此 distribution **不再编译
或安装 agent 接口**,只做一件事:**把宿主接到 oc_app 的 live 端点,并以可回滚的 owned-file 事务
管理那几份「无法 live 获得的静态引导物」的安装生命周期。**

```text
oc_app capability manifest (.gen/oc-app-capability-manifest.v2.json)
  → resolve(取 oc-app MCP endpoint)→ plan → render(引导文件集)→ package
  → install/apply → reconcile/sync → doctor/rollback → leave
```

它不读取业务领域源码,不部署 oc_app/Storage 等内部服务,也不拥有 Runner 源码。

## 只安装「无法 live 获得的引导物」

| 引导物 | 为什么必须静态 |
| --- | --- |
| MCP server 注册(`.mcp.json` / Codex config / Hermes `config.overrides`) | 宿主须先有指针才能连 oc_app |
| 宿主原生 hooks(session/lifecycle) | 宿主本地配置,不走 MCP |
| project-context 规则文件(CLAUDE.md / AGENTS.md / SOUL.md) | 每项目一份静态规则 |
| plugin / marketplace 清单 | 宿主发现插件所需 |

agent 接口内容(profiles、commands、skills、operation filter、披露)**全部 live**,不再进包。

## 目录

```text
cli/         curl 安装的 `oc`;join/sync/doctor/upgrade/leave/runner/run
targets/     CC/Codex/Hermes 引导描述符:mcp_registration · lifecycle · project_context · install/uninstall
resolve/     读 capability manifest → 唯一的 oc-app MCP server
plan/        target policy → 无文件 bytes 的 InstallationPlan(仅 MCP 注册 + lifecycle + conformance)
render/      InstallationPlan → target-native 引导 RenderedTree(bytes)
package/     deterministic、repo-less bundle
apply/       owned-file transaction、InstalledState、rollback、对称 uninstall
lifecycle/   target-neutral policy + CC/Codex 薄 hook adapter
bundle/      只读 HTTP release route
tests/       install/upgrade/tamper/rollback/uninstall 契约
```

`InstallationPlan` 记录 MCP registration、lifecycle bindings 与 native/emulated conformance;它不含
文件内容。只有 `RenderedTree` 出现目标路径和 bytes。每个 package 同时携带 plan digest 与
rendered-tree digest,避免 renderer 变化被误记成上游业务变化。

## 三个目标形态(都只装引导)

- **Claude Code**:`.claude-plugin/plugin.json` + `.mcp.json` + hooks;命令与能力 live 走 MCP;
- **Codex**:本地 marketplace + `.codex-plugin/plugin.json` + `.mcp.json`(native bearer token)+ session hook;
  Codex 暂不消费 MCP prompt,命令期间经 MCP tool 可达,等上游补 `prompts/get`;
- **Hermes**:home 级 `config.overrides.yaml` 注册 oc-app(合并进 `config.yaml`,保留用户 key、
  权威设 `mcp_servers`),用户 config/session/memory 分离。

所有 target 都用 `~/.oc/installations/<target>/<scope>.json` 记录拥有的文件和 release。未知文件默认不动;
prepare 后先做目标原生注册/校验,成功才 commit,失败按 pending receipt 精确 rollback。

`oc sync` 首次切到 v2 时,仅在检测到旧 Team projector 的 `~/.claude/oc/harness-version` ownership
stamp 后归档旧 commands/agents/hooks 和对应 settings;原生校验失败会恢复文件和原始 settings,
用户自有 hook/配置不参与迁移。Runner 是 `runner/` 发布的独立 opaque component,只由
`oc runner install` 安装,不随基础 join 偷装。

终态设计与迁移记录见
[`../docs/briefs/distribution-final-shape-spec-and-plan.md`](../docs/briefs/distribution-final-shape-spec-and-plan.md)。

```bash
python3 distribution/package/build_release.py
python3 distribution/tests/selftest_v2.py
```
