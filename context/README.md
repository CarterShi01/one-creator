# `context/` —— 上下文的声明层

<!-- design-ref: context-plane -->

> 🧭 **架构/现状见 [`docs/design/context-plane.md`](../docs/design/context-plane.md)**(`canon: context`)。
> 本文只讲「目录里有啥、怎么跑」,**不复述架构真相**(ADR 0030)。
> 决策增量:[ADR 0086](../docs/adr/0086-context-registry-merge-persistence-tiers.md)(注册表合一 · 持久度三档)·
> [ADR 0085](../docs/adr/0085-context-three-layer-attribution-a2a-mcp-lifecycle.md)(三层归位)·
> [ADR 0080](../docs/adr/0080-context-plane-first-class-carriers-registry.md)(立为一级模块)。

## 先记住三句

1. **Context 的本体是「一个 WorkItem 从开到关的生命周期 + 每一步什么必须写下来」。**
   传归 A2A、读归 MCP、卡内归 Hermes;**OC 自己只有两个动作:溢出即写下来、关单即汇总留长期。**
2. **组织轴是「持久度」一根**(ADR 0086):卡内(Hermes 自足,零文档,不入表)→ **单期** `tier 1`
   (与一个 WorkItem 同生共死)→ **长期** `tier 2`(系统存续)/ `tier 3`(跨任务累积)。
   每档分 `archive`(全收 · 不可变)与 `curated`(精选 · integral)两挡。
   **两个动词就是两次跃迁。** 三档全表见 [context-plane §2.4](../docs/design/context-plane.md)。
3. **本目录一份实例文档都不装。** 只装声明(该长什么样)。实例住各项目 `docs/**` 与
   `hermes-home/memories/`;运行态住 `brain-mcp/`。三层分离见 ADR 0069。

## 目录

| 路径 | 干什么 |
|---|---|
| `core/context-registry.yaml` · `core/context-registry.schema.json` | **Context 注册表**(ADR 0086 合并表):`templates:` 访问层(5 条 MCP Resource Template)+ `harvest_specials:` + `entries:` 条目层(13 条,按 tier×kind 排) |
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

python3 context/context-ops/validate_registry.py             # 校验真实注册表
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

## 加一个条目 / 一条模板

1. 往 `core/context-registry.yaml` 加一条(新字段/新取值 → **先改 schema**,出生控制);
2. `entries[]` 必填 `id/tier/kind/form/reads_via/harvest/status`;
   `form: doc` 还要 `dir`+`schema`,`form: store` 则这三键**不得出现**(判别式,不是留空);
3. `reads_via` 指向 `templates[].name`;新 scheme 就先加一条 template(scheme 从 `uriTemplate` 派生);
4. 实现读法后再把 `status` 从 `planned` 翻成 `implemented`;
5. 运行侧从 `api.read_schemes()` 取白名单 —— **不要**在 `context_reader.py` 里加 `elif`;
6. 新加的 `schema`/`template` 文件**必须同时进 `install-context.sh` 的 cp 清单**(validator 查这条;
   教训:0057 曾只加 CI 引用没加 cp,新装项目 CI 必红)。
