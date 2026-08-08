# `context/` —— 上下文的声明层

<!-- design-ref: context-plane -->

> 🧭 **架构/现状见 [`docs/design/context-plane.md`](../docs/design/context-plane.md)**(`canon: context`)。
> 本文只讲「目录里有啥、怎么跑」,**不复述架构真相**(ADR 0030)。
> 决策增量:[ADR 0100](../docs/adr/0100-context-layers-subject-axis-root-branch-compact-promote.md)(主体轴 · carrier 派生视图)·
> [ADR 0086](../docs/adr/0086-context-registry-merge-persistence-tiers.md)(注册表合一 · 持久度三档)·
> [ADR 0085](../docs/adr/0085-context-three-layer-attribution-a2a-mcp-lifecycle.md)(三层归位)·
> [ADR 0080](../docs/adr/0080-context-plane-first-class-carriers-registry.md)(立为一级模块)。

## 先记住三句

1. **Context 的本体是「喂给某个用户逻辑计算主体的输入」:无界增长、不断积累、可定期清理或精简。**
   主体是 `hand-session` / `workitem` / `project` / `principal`;`tier` 从 `(subject, medium)` 派生。
2. **声明住各 domain 的 `domain.yaml`。** `context/` 只保留 schema、ref 语法、读模板、
   生命周期规则与派生校验;旧 registry 文件已退役。
3. **本目录一份实例文档都不装。** 只装声明(该长什么样)。实例住各项目 `docs/**` 与
   `hermes-home/memories/`;运行态住 `brain-mcp/`。三层分离见 ADR 0069。

## 目录

| 路径 | 干什么 |
|---|---|
| `domain.yaml` | Context 自己拥有的读模板(`resources.read`)与 `harvest_specials`;条目兼容视图由各域 `carriers[]` 派生 |
| `core/domain-manifest.schema.json` | 各 domain manifest 的 schema,含 `carriers[]` 与 Context 读模板扩展字段 |
| `core/*.schema.json` | 各文种 frontmatter schema;单期档以 `workitem_ref` 为键 |
| `materialize/` | 分发与生成:`templates/{durable,single}/` · `install/install-context.sh` · `ci/adr-validate.yml` |
| `context-ops/` | 验收/物化:`validate_registry.py` · `validate-adr.py` · `gen-{adr,design,work}-index.py` · `create-workitem-context.py` · selftests |
| `reference/` | 上游 miner(spec-kit / bmad 镜像 + `sources.yaml`);`skills/` 是**冻结快照** |
| `api.py` | 声明侧读门:`entries()` · `templates()` · `read_schemes()` · `resource_templates()` · `doc_ids(tier=)` · `harvest_destinations()` · `parse_ref`/`build_ref` · `validation_errors()` |

> **模板目录名对齐 tier**:`templates/durable/` = tier 2 长期档,`templates/single/` = tier 1 单期档。
> validator 钉住这条(`tier==1 ⇒ templates/single/`),目录结构无法与模型漂移。
> ⚠️ 但 **install 落到项目侧仍叫 `<ADR>/templates/work/`** —— 项目侧 runtime 不改名(ADR 0049 D1)。

## 自检

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8      # Windows 开发机:脚本假定 UTF-8

python3 context/context-ops/validate_registry.py             # 校验 Context derived view
python3 context/context-ops/validate_registry.py --selftest   # 11 条不变量的红绿例 + 派生断言
python3 context/context-ops/validate-adr.py docs/adr          # 记录类 frontmatter + 生命周期
python3 context/context-ops/selftest_doc_lifecycle.py
python3 context/context-ops/selftest_workitem_docs.py
```

⚠️ **改了 `core/` 或 `context-ops/` 必须重跑 install 并提交产物** —— `docs/adr/` 下那套是
`install-context.sh` 的**输出**(本仓装自己),不是手抄副本。`context-validate.yml` 有漂移门守着:

```bash
context/materialize/install/install-context.sh . one-creator docs/adr
git checkout -- .github/workflows/adr-validate.yml    # 本仓那份是「本仓实例」(STRICT=1),不随模板
```

## 加一个 carrier / 一条模板

1. 在拥有真相的 domain 的 `domain.yaml` 加 `carriers[]` 条目;新字段/新取值先改 `core/domain-manifest.schema.json`。
2. `reads_via` 指向 `context/domain.yaml` 的 `resources.read[].name`;新 scheme 先加一条 read template。
3. 若要暴露成旧 entry 兼容视图,同步 `context/context-ops/derive_tier.py` 的 legacy 映射与 `context/api.py` 的派生规则。
4. 实现读法后再把 carrier `status` 从 `planned` 翻成 `implemented`。
5. 运行侧从 `api.read_schemes()` 取白名单;ref 解析集中在 `context/api.py`。
6. 新加的 `schema`/`template` 文件**必须同时进 `install-context.sh` 的 cp 清单**(validator 查这条;
   教训:0057 曾只加 CI 引用没加 cp,新装项目 CI 必红)。
