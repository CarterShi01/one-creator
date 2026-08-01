# `context/` —— 上下文的声明层

<!-- design-ref: context-plane -->

> 🧭 **架构/现状见 [`docs/design/context-plane.md`](../docs/design/context-plane.md)**(`canon: context`)。
> 本文只讲「目录里有啥、怎么跑」,**不复述架构真相**(ADR 0030)。
> 决策增量:[ADR 0085](../docs/adr/0085-context-three-layer-attribution-a2a-mcp-lifecycle.md)(三层归位)·
> [ADR 0080](../docs/adr/0080-context-plane-first-class-carriers-registry.md)(立为一级模块)。
> 怎么落:[`docs/briefs/context-lifecycle-spec-and-plan.md`](../docs/briefs/context-lifecycle-spec-and-plan.md)。

## 先记住两句

1. **Context 的本体是「一个 WorkItem 从开到关的生命周期 + 每一步什么必须写下来」。**
   传归 A2A、读归 MCP、卡内归 Hermes;**OC 自己只有两个动作:溢出即写下来、关单即汇总留长期。**
2. **本目录一份实例文档都不装。** 只装声明(该长什么样)。实例住各项目 `docs/**` 与
   `hermes-home/memories/`;运行态住 `brain-mcp/`。三层分离见 ADR 0069。

## 目录

| 路径 | 干什么 |
|---|---|
| `core/genres.yaml` · `core/*.schema.json` | 文种注册表与 frontmatter schema;工作面以 `workitem_ref` 为键 |
| `core/carriers.yaml` · `core/carriers.schema.json` | 承载注册表 —— ⚠️ **ADR 0085 已裁定退役,但仍在线**(见下) |
| `materialize/` | 分发与生成:`templates/{knowledge,work}/` · `install/install-context.sh` · `ci/adr-validate.yml` · `compile/gen-contracts.py` |
| `context-ops/` | 验收/物化:`validate-adr.py` · `gen-{adr,design,work}-index.py` · `create-workitem-context.py` · selftests |
| `reference/` | 上游 miner(spec-kit / bmad 镜像 + `sources.yaml` + `sync-source.sh`) |
| `api.py` | 声明侧读门:`carriers()` · `read_schemes()` · `carrier_for_scheme()` · `planned_carriers()` · `validation_errors()` |
| `.gen/context-protocol.v1.json` | 生成契约 —— ⚠️ **至今零消费方**,P4 决定接上还是删 |

## ⚠️ 过渡状态(2026-08-01,读代码前先看这段)

ADR 0085 已**裁定**:承载注册表 `carriers.yaml` 退役,其字段由 MCP Resource 原生结构取代
(custom URI scheme · Resource Template · `annotations.audience`/`priority`/`lastModified`);
`context_read` 从 MCP **Tool** 改为 MCP **Resources**。

**但那是决定,不是事实。** 截至本文,`carriers.yaml` 与 `api.py` 仍是
`brain-mcp/native/context/context_reader.py` 的活依赖,CI 仍在守它。

→ **改动纪律**:P2 之前,新增/修改承载**仍走 `carriers.yaml`**(下节的旧姿势有效);
不要因为「反正要退役」就绕过注册表加 `elif`。退役由 P2 一次性完成。

## 自检

```bash
python context/context-ops/validate_carriers.py --selftest   # 每条规则的红绿例 + 契约断言
python context/context-ops/validate_carriers.py              # 校验真实注册表
python context/materialize/compile/gen-contracts.py --check   # .gen 契约是否已同步
python context/context-ops/validate-adr.py docs/adr           # 记录类 frontmatter + 生命周期
python context/context-ops/selftest_doc_lifecycle.py
python context/context-ops/selftest_workitem_docs.py
```

> 💡 **Windows 开发机**:这些脚本假定 UTF-8。cp1252 默认编码下会炸在读 schema / 打印对勾上,
> 跑之前 `export PYTHONUTF8=1 PYTHONIOENCODING=utf-8`。

## 加一种承载(P2 之前的旧姿势)

1. 往 `core/carriers.yaml` 加一条(新字段/新取值 → **先改 schema**,出生控制);
2. 实现读法后再把 `status` 从 `planned` 翻成 `implemented`;
3. 运行侧从 `api.read_schemes()` 取白名单 —— **不要**在 `context_reader.py` 里加 `elif`;
4. 重跑 `gen-contracts.py` 刷 `.gen` 契约并提交(CI 守 `--check`)。

> P2 之后这一节整体替换为「注册一个 MCP Resource Template」。
