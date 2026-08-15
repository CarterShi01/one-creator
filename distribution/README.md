# `distribution/` — Agent 接口的交付、安装与收敛

Distribution 只消费两份目标无关 release：

```text
AgentProfileRelease + Brain McpClientManifest
  → resolve → render → package → publish
  → install/apply → reconcile/sync → doctor/rollback
```

它不读取 Team、Domain 或 Brain 源码，不部署 Brain/Storage 等内部服务，也不拥有 Runner 源码。

## 目录

```text
cli/             curl 安装的 `oc`；join/sync/doctor/runner/run
targets/         CC/Codex/Hermes feature、project-context 与安装描述符
resolve/         跨 release join 与 applicability 校验
render/          target-native plugin/profile 文件树
package/         deterministic、repo-less bundle
apply/           owned-file transaction、InstalledState、rollback
entrypoints/     用户 workflow spec
lifecycle/       vendor-neutral 策略与 CC hook 实现
bundle/          只读 HTTP release route
tests/           package/install/upgrade/tamper/rollback 契约
```

## 三个目标形态

- Claude Code：`.claude-plugin/plugin.json` + agents/skills/commands/hooks + `.mcp.json`；
- Codex：本地 marketplace + `.codex-plugin/plugin.json`，Profile/command 明确降级成 Skill；
- Hermes：native Provider profiles，Distribution owned content 与用户 config/session/memory 分离。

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
