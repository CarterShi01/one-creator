# dumper — 私域 ↔ 公网的双向消毒关卡

> ⚠️ **名字是化石,别被它骗了。** `dumper` 得名于"把快照 **dump** 到 bus",
> 而 bus 已于 2026-07-26 完全退出(ADR 0072 §7)。**本目录现在不 dump 任何东西。**
> 已有一份规格准备把它并进 `brain-mcp/` 并按职责重新命名:
> [`docs/briefs/dumper-into-brain-mcp-migration-spec-and-plan.md`](../docs/briefs/dumper-into-brain-mcp-migration-spec-and-plan.md)。
> 在那之前,请按下面写的**实际职责**来理解它。

## 它到底是什么

**不是数据搬运工,是边界。** 它没有进程、没有端口、不是服务 ——
**它是一个被 `brain-mcp` 当库 import 的目录**,消费方只有三个:

| 消费方 | 用这里的什么 |
|---|---|
| `brain-mcp/serve/cockpit_routes.py` | `snapshot.build()` → `GET /cockpit/snapshot` |
| `brain-mcp/serve/admission_routes.py` | `admission.export_public()` → `GET /admission` |
| `brain-mcp/intent/control/declare_api.py` | `intents.validate()` + `apply.py` 的 applier |

(仓外还有两个把 `snapshot.build()` 当库调的:`project/project-ops/sensors.py` 与 `e2e/mock/mock_brain.py`。)

## 三个职责

```
出境  adapters/ ×9  →  snapshot.py  →  whitelist.py  →  公网面板
入境  intents.py(校验)  →  apply.py(落声明层)
钥匙  admission.py(token 生成/撤销 · 只落 sha256)
```

### ① 出境减法(`whitelist.py`)—— 最硬的一条

私域 → 公网**唯一的**收窄关卡,而且是**构造式**的:

> **pick 什么才有什么。** 不是"过滤掉敏感字段",是"只有列进白名单的字段才可能出现"。

具体形态能看出它防什么:
- `numbers_only()` — 成本只留数值,**字符串一律丢弃**;底层探头形状怎么变都漏不出内容
- `_presence()` — `system.yaml` 里人写的备注串(如 `TODO(创始人确认):…`)**只出布尔**
- `error_text()` — 错误串出境前抹掉宿主绝对路径(路径是拓扑,不是状态)
- `PROJECT_KEYS` 刻意**不含** `local_workdir` / `git_remote` / `note`

**默认是"出不去",要出去得写进白名单。**

### ② 入境校验(`intents.py`)—— 公网写的是提案,不是真相

`validate()` 过白名单字段 + slug 形状 + 闭集对账(area 必须在 active 领域里、
goals 必须在 active 目标里)。`TARGETS` 闭集与 `oc-cockpit/panel/src/intents.ts`
是一对镜像,**必须一起改**。

### ③ 钥匙(`admission.py`)—— 明文只出现一次

`generate()` 的返回值是私域持有明文的唯一时刻,清单里只落 sha256
(`.state/admission_keys.json`,gitignored)。公网只拿到 hash 列表,现算现比 ——
**公网机被攻陷也拿不到任何可用 key。**

## 它写哪些文件(2026-07-28 更正)

> 本文档此前写着「**只读纪律(硬约束):只读其他目录,不改其他目录**」。
> **那句话是假的**,而且被本目录最大的文件推翻:

`apply.py` 的 applier **会写**:

| 落点 | 由谁 |
|---|---|
| `project/core/<slug>.yaml` | `_apply_project` |
| `goal/core/goals.yaml` | `_apply_goal` |
| `goal/core/areas.yaml` | `_apply_area` |
| `team/core/roster.yaml` · `resources.yaml` | `_apply_team`(写后跑 `validate_roster`,红则整文件回滚) |
| 项目 memory | `_apply_memory`(经 `memory_tools.write()`) |

`docker-compose.yml` 甚至专门为此把 `./goal` 以**可写**方式挂进 orchestrator。

**仍然成立的那一半**:所有**读**一律经既有公开读面(`kanban_tools` / `team_tools` /
`memory_tools` / `notebook_tools` / `infra_view`),**不 patch、不改签名、不加侵入式钩子**。
写只经上面那张表里的 applier,别处一律只读。

## 布局

```text
_bootstrap.py   sys.path 引导(沿用 brain-mcp 的 flat 模式)
whitelist.py    出境:显式字段白名单 —— 快照【只能】由它构造
intents.py      入境:外部提案的校验(零依赖,只 import re)
apply.py        入境:applier(声明层落盘)+ 一段已死的 bus main
admission.py    钥匙:token 生成/撤销/hash 清单
snapshot.py     组装快照 + 逐源容错(12 个源)
dump.py         CLI(--selftest / --dry-run);其 --bus 推送部分已死
adapters/       9 个只读适配器
fixtures/       离线样本(本机即可跑,不需脑宿主)
focus.yaml      手动维护的焦点/不做清单
```

> ⚠️ `focus.yaml` 是**创始人手写的真相源,住在投影层里** —— 位置错配(见迁移规格 §5.3,
> 计划搬去 `goal/core/`)。`snapshot.py` 里注着"唯一无系统源的一块"说的就是它。
>
> 🪦 `cron.sh` 与 `dump_bundle.py` 已于 2026-07-28 删除(纯 bus 死件,git 历史里有)。

## 三条设计不变式

1. **可用性不做乘法**:任一源挂掉只把它自己标 `ok:false`,其余字段照常产出。
2. **快照只能由白名单构造**:不允许"序列化整个对象再删几个字段"。
3. **请求路径上不许探测、不许有副作用**(2026-07-27 重构):
   要探测的(health / infra / usage)一律由 cron 落盘、请求侧只读;
   原地更新的(看板/声明层/记忆/笔记本/焦点)实时读、零缓存。
   → **缓存只用来省"探测",绝不用来省"读文件"。**
   `snapshot.selftest()` 里有打桩断言盯着前两条不被破坏。

## 本机怎么跑

裸 host(无 hermes/docker)上多数探头会失败 —— **这不是错误,是预期**:

```bash
python3 dumper/dump.py --dry-run     # 打印快照;裸 host 上各源 ok:false,结构照样完整
python3 dumper/dump.py --selftest    # 自检(含请求路径纪律的行为断言)
python3 dumper/apply.py --selftest   # applier 的离线落地验证
```
