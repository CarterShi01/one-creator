# `context/` — 工作过程中产生的上下文

<!-- design-ref: context-layers -->
> 🧭 架构/现状见 [`docs/design/context-layers.md`](../docs/design/context-layers.md)。
> 本文只答"这个目录里有什么、怎么跑"。

## 它管什么

**工作过程中产生的、无界积累、可定期精简的东西。** 一句定义推出全部字段:

> context = 喂给某个主体的输入,它**无界增长、不断积累、可定期清理或精简**。

它自己也是一个**一级公民**(有 `domain.yaml`),与 `team`/`project`/`goal`/`infra` 平级。

**它不管什么**(两条边界,2026-08-08 划清):

| 不归它 | 归谁 | 为什么 |
|---|---|---|
| 「这东西怎么到 LLM 手里」 | [`disclosure/`](../disclosure/) | 那是**默认视野**,与"怎么积累"正交 |
| 「一级资源的真相在哪、能怎么改、谁管」 | [`domain/`](../domain/) | Domain Manifest 是资源管理协议;8 个 domain 里只有 4 个有 `carriers[]` |

## 总-分-分

**总**持协议与读门,**分**是 component —— 一个 component = 一类上下文的**协议与工具**。

```
context/
├── api.py                       总 · 唯一读门:carriers() / doc_ids() / parse_ref() / orphan_errors()
├── domain.yaml                  总 · 它自己的 Domain Manifest + 全部 context 域的 carriers[]
├── core/carrier.schema.json     总 · 一条 source 的字段闭集(additionalProperties: false)
├── materialize/
│   ├── compile/carriers.py      总 · 编译 → .gen/carrier-catalog.yaml
│   ├── install/                 总 · 装机分发(标准件怎么进一个新项目)
│   └── ci/adr-validate.yml      总 · CI 模板
├── ops/
│   ├── derive_tier.py           总 · tier = f(subject, medium) 唯一实现
│   └── validate_carriers.py     总 · 结构闸 + ref scheme 登记闸 + 红绿例
│
├── documents/                   分 · 六文种(标准的上下文工程)
│   ├── core/*.schema.json           adr · design-doc · research-doc · product-doc · ops-doc
│   ├── materialize/templates/durable/
│   └── ops/                         validate-adr · gen-{adr,design}-index · selftest_doc_lifecycle
├── workitem/                    分 · 一件活的单期上下文
│   ├── core/work-doc.schema.json
│   ├── materialize/create-context.py    物化器(跑在手上 —— 大脑对 repo 只读)
│   ├── materialize/templates/single/
│   └── ops/                             gen-work-index · selftest_workitem_docs
├── memory/                      分 · 中心化记忆(只有协议;实现在 brain-mcp/domains/memory/)
└── session/                     分 · 会话(federated,OC 不拥有,只接上浮边)
```

**每个分沿用四段骨架 `core/ + materialize/ + ops/`**(同 `team`/`project`/`goal`),
不发明第七种目录形态 —— 只是把它用在 component 一级。

`memory/` 与 `session/` 今天是空目录:它们的 truth 不归 context(分别是 `memory` 域与 federated),
context 只出协议。**空目录是诚实的**:它说明这一类 context 存在、且它的工具不在这里。

## 声明源不在这里

`carriers[]` 住**拥有真相的那个 domain**(ADR 0099):

| 声明在 | 条数 | component |
|---|---|---|
| `context/domain.yaml` | 8 | resident 2 + documents 6 |
| `workitem/domain.yaml` | 4 | workitem |
| `memory/domain.yaml` | 5 | memory |
| `execution/domain.yaml` | 2 | session |

`api.py` 只是**读门**:把散在各域的 `carriers[]` 汇成一张表。
`component` 字段说它归哪个分,同时是 `schema`/`template` 的解析基准
(`context/<component>/core/` 与 `context/<component>/materialize/`)。

## 怎么跑

```bash
python3 context/ops/validate_carriers.py                       # 声明校验 + 全局表
python3 context/ops/validate_carriers.py --carriers --scheme-registration
python3 context/ops/validate_carriers.py --selftest            # 红绿例(没有红例的门是假门)
python3 context/materialize/compile/carriers.py --check        # 派生物漂移门

python3 context/documents/ops/validate-adr.py                  # 文档标准
python3 context/documents/ops/selftest_doc_lifecycle.py
python3 context/workitem/ops/selftest_workitem_docs.py
```

## 加一条 source 要做什么

1. 在**拥有真相的 domain** 的 `domain.yaml` 加一条 `carriers[]`;
   新字段/新取值先改 `core/carrier.schema.json`(闭集,`additionalProperties: false`)。
2. 定 `component` —— 它决定 schema/template 去哪找。
3. 若 `exposure: documented`,**必须在 `CLAUDE.md` 里真的提到它的 `dir`** —— 闸会红。
4. 若新增 ref scheme:**五处同时登记**(见 `docs/design/memory-plane.md` §2)。
5. 重跑编译器并提交 `.gen/carrier-catalog.yaml`。
