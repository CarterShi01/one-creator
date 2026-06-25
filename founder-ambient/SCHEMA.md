# ambient-as-code — scheme 总览

定制 scheme `ambient/v0`。本文件是**契约总览 + 索引**;每个 entity 的可校验 schema 在
[`schemas/`](schemas/)，CI validator(待建)按它们检查 `declared/`、`derived/`、`situational/` 的漂移
（同 [[consistency-invariants-as-ci-rules]]：声明↔现实漂移即编译失败）。

## 不变式(scheme 的硬规则)

1. **每个 domain 必须有 schema** —— `ambient.yaml#domains.<d>.schema` 存在且文件存在。
2. **kind 二选一**:`declared`(人手写) | `observed`(机器采)。observed 的 state 必由 `sources/` 归约，不得手改。
3. **state 文件类型与 kind 匹配**:declared→`declared/*.local.md`(frontmatter 带 schema)；observed→`derived/*.amb.yaml`。
4. **真实数据不进 git**:凡含真实值的文件命中根 `.gitignore`(见 README 隐私边界)。
5. **优先级**:同一字段 observed > declared；两者皆无才回落 notebook(人工)。

## entity schemas

| domain | kind | schema | 一句话 |
|---|---|---|---|
| person | declared | [`schemas/person.schema.yaml`](schemas/person.schema.yaml) | 你是谁 + 当前带宽/专注(人设向量) |
| relation | declared | [`schemas/relation.schema.yaml`](schemas/relation.schema.yaml) | 人际图:谁→角色→信任→最近交互 |
| workspace | observed | [`schemas/workspace.schema.yaml`](schemas/workspace.schema.yaml) | 机器/项目/服务健康(系统构建环境) |
| portfolio | observed | [`schemas/portfolio.schema.yaml`](schemas/portfolio.schema.yaml) | 持仓/现金/敞口快照 |
| policy | — | [`schemas/policy.schema.yaml`](schemas/policy.schema.yaml) | 声明式阈值:命中→提醒/规划 |
| situational | — | [`schemas/situational.schema.yaml`](schemas/situational.schema.yaml) | 态势 digest + `context_for_brain` |

## schema 写法约定

- 用 YAML 描述(贴近 JSON Schema 的子集,够 validator 用,人也好读)。
- 顶层 `kind:` 标 declared/observed；`required:` 列必填；枚举用 `enum: [...]`。
- 每个 domain 都带 `updated_at: timestamp`(observed 由 runner 写,declared 人维护)。

## 消费契约(给手/大脑)

ambient 经 **MCP resource** 暴露(L2，defer)：`amb://person`、`amb://workspaces` …
任何 MCP 客户端(CC/Codex/Hermes，见 [[im-info-gateway-topology]])`read_resource` 即拿到当前状态。
在 MCP 就绪前，过渡消费 = 直接读 `derived/*.amb.yaml` + `situational/*.yaml`。
