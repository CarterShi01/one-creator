# dumper — 脑 ↔ 面板经 bus 交互的集合地

one-creator 侧**所有**与 OPC Cockpit 相关的代码只住这里(创始人定,2026-07-25)。

- **权威设计**:`docs/design/opc-cockpit.md` · ADR **0062 / 0063 / 0064**
- **执行计划与契约**:`oc-cockpit` 仓库的 `PLAN.md` 与 `FIELD-MAP.md`

## 只读纪律(硬约束)

> **只读其他目录,不改其他目录。**

所有对底层的访问一律经**既有公开读面**:

| 真相源 | 读法 | 归属 |
|---|---|---|
| kanban | `kanban_tools.board_digest()` | `brain-mcp/native/kanban/` |
| usage | `sweep.sweep()` | `team/team-ops/usage/` |
| health | `import doctor; doctor.run_check()` | `infra/ops/` |
| team | `team_tools` | `brain-mcp/native/team/` |
| memory | `memory_tools` | `brain-mcp/native/memory/` |
| notebook | `notebook_tools` | `brain-mcp/native/notebook/` |

**不 patch、不改签名、不加侵入式钩子。** 任何"必须改其他目录才能做"的事,先停下来报给创始人。

⚠ 已知的只读耦合:`doctor.run_check()` 并非声明的公开 API,它变了本目录会坏。
`selftest` 里有一条契约测试盯着它。

## 两条流

```text
状态流  dump.py   读真相源 → brain/latest.json → 覆盖式推 bus 的 brain 分支(cron 10 分钟)
意图流  apply.py  pull bus 的 cockpit 分支 → 白名单校验 → 经既有控制面应用 → 回写 applied_intents
```

## 布局

```text
_bootstrap.py   sys.path 引导(沿用 brain-mcp 的 flat 模式)
whitelist.py    显式字段白名单 —— 快照【只能】由它构造
snapshot.py     组装快照 + 逐源容错
dump.py         M1a CLI
apply.py        M1b CLI
focus.yaml      手动维护的焦点/不做清单(本目录唯一的手写数据)
adapters/       各真相源的只读适配器
fixtures/       离线样本(本机即可跑,不需脑宿主)
```

## 两条设计不变式

1. **可用性不做乘法**:任一源挂掉只把它自己标 `ok:false`,其余字段照常产出。
   底层的 `sweep()` 本来就是这么做的(逐探头 `__error__`),本目录沿用同一形状。
2. **快照只能由白名单构造**:不允许"序列化整个对象再删几个字段"。
   `whitelist.py` 里 pick 什么就有什么。

## 本机怎么跑

裸 host(无 hermes/docker)上所有探头都会失败——**这不是错误,是预期**:

```bash
python3 dumper/dump.py --dry-run     # 打印快照;裸 host 上各源 ok:false,结构照样完整
python3 dumper/dump.py --selftest    # 自检
```
