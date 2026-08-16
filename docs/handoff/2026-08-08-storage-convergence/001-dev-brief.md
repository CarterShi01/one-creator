---
ticket: 2026-08-08-storage-convergence
seq: 001
side: dev
---

# 存储收敛(中心 Memory 空间)— 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 基于哪个 commit

```
one-creator@a7b9748d   存储收敛 M0-M4 全部代码 + 配套三道闸 + ADR 0098
```

设计:[`docs/design/5-storage/storage.md`](../../design/storage-plane.md) ·
[`docs/design/1-citizens/bodies.md`](../../design/memory-plane.md)
计划:[`docs/briefs/storage-convergence-spec-and-plan.md`](../../briefs/storage-convergence-spec-and-plan.md)
决策:[ADR 0098](../../adr/0098-memory-centralization-position-is-a-constant.md)

## 一句话背景

tier1 单期 Context 与 tier3 项目长期记忆合并进**一个中心化 markdown 空间**;
手侧只留可丢弃 cache。由此 ADR 0096 的**跨机那半**(`locations`/`shared_at`/
`sharing_required()`/`staleness()`/`oc-work-bus`)**整体删除** ——
Memory 中心化之后**位置是常量**,那套复杂度存在的唯一理由消失了。

**开发机上能做的全做完了**(代码、闸、迁移脚本、10 条 M0 里的 8 条)。
剩下的四件**依赖核心机上的真实数据或真实部署**,只能你跑。

---

## 请 core 执行

### ① 前置(不过就停,别往下走)

```bash
cd /one-creator && git pull --ff-only

python3 --version                       # 期望 ≥ 3.12
df -h / | tail -1                       # ADR 0097 那轮卡在 8.6 GB / 90%
ls ~/.oc/work 2>/dev/null | head        # 手侧单元存量
ls -d "$HERMES_HOME"/projects/*/ 2>/dev/null | wc -l
```

**如果 Python < 3.12**:不是拦路虎,继续往下走,只是把引擎关掉:

```bash
export OC_MEMORY_ENGINE=fs
```

兜底后端的**读写与归属一个字不受影响**,只有检索降级为朴素扫描 ——
而按地址取整篇(约 90% 的用量)本来就不需要索引。**请把版本号回报,别自己决定装不装。**

### ② 装引擎(Python ≥ 3.12 才做)

```bash
pip install basic-memory                 # 0.22.1,110+ 依赖,含 onnxruntime/fastembed
bm --version
bm project add oc-memory "$HERMES_HOME/memory"
```

### ③ 迁移(三步,每步可停)

```bash
python3 tools/migrate_memory_space.py --dry-run    # 1. 只看计划,不写盘
python3 tools/migrate_memory_space.py              # 2. 真迁(**复制,不删原件**)
python3 tools/migrate_memory_space.py --verify     # 3. round-trip 比对正文哈希
```

**`--verify` 有一条问题都不要 `--cutover`。** 原件留着,失败原地重来。

### ④ 补测 M0 遗留的两条

```bash
# #10 真实规模 —— 开发机上单条 reindex 固定 8.5s,想知道 106 件是什么量级
time bm reindex

# #8 移动语义 —— 收割(tier1→tier3)要移目录,索引跟不跟?
UNIT=$(ls -d "$HERMES_HOME"/memory/*/wi_* 2>/dev/null | head -1)
echo "$UNIT"
mv "$UNIT/context/spec.md" "$HERMES_HOME/memory/$(basename $(dirname $UNIT))/moved-spec.md"
bm reindex
bm tool search-notes "$(head -c 40 "$HERMES_HOME/memory/$(basename $(dirname $UNIT))/moved-spec.md" | tail -c 20)"
# 看返回的 file_path 指的是新位置还是旧位置
```

### ⑤ doctor 转绿

```bash
python3 infra/infra-ops/doctor.py 2>&1 | grep -iE "memory-space|memory-index-engine"
```

`components.yaml` 已加这两条。**装上不等于接上** —— gateway-default 停 9 天无人知那次,缺的就是这一步。

---

## 怎么算成功

- ① `python3 --version` 有明确回报(≥3.12 或走 fs 兜底,二选一,不含糊)
- ③ `--verify` 输出 `verify: 比对 N 份 · 0 处问题`
- ④ `bm reindex` 有耗时数字;移动语义有一个明确的"跟随 / 不跟随"结论
- ⑤ doctor 里那两行是绿的

## 怎么算失败(以及失败时请额外贴什么)

| 失败 | 额外贴 |
|---|---|
| `--dry-run` 说 "没有可迁的东西" | `echo $HERMES_HOME`、`ls ~/.oc/work`、`ls -d $HERMES_HOME/projects/*/` |
| `--verify` 报"正文不一致" | **那一条**的 src/dst 路径 + 各自 `head -20`(不要贴整个文件) |
| `pip install basic-memory` 失败 | 失败命令 + 退出码 + 前后各 ~20 行 |
| doctor 那两行红 | 那两行 + `ls -d $HERMES_HOME/memory` |

## 已知风险 / 不可逆动作

- **`--cutover` 会删原件,且不可逆。** 本轮**不要用它** —— 先让中心与原件并存一段时间,
  确认一切照跑再单独决定。这条我刻意没写进上面的执行步骤。
- **引擎会写回文件**:往 frontmatter 注入 `permalink:` 键。OC 的四个键逐字保留,
  但 **git 会看到引擎产生的 churn**。第一次 `bm reindex` 后 `hermes-home` 的备份 diff 会变大,
  这是已知代价不是故障。
- **磁盘**:迁移期同时存在原件 + 中心副本 + 索引。若 `df` 显示紧张,先清
  `cron/output`(ADR 0097 已判它移出备份)。
- 迁移脚本**默认只复制**,所以中途失败是安全的:删掉 `$HERMES_HOME/memory` 重来即可。

## 顺便:三个 orphan 字段等你决定(不急,但别忘)

`brain-mcp/tests/selftest_orphan_fields.py` 会持续报这三条,直到有人做决定 ——
每条只有两条出路:**接消费点,或者删**。

| 字段 | 现状 | 该接哪儿 |
|---|---|---|
| `machines.machine_type` | **schema 必填、5 台全填、零消费者** | 恢复策略(容器重建 vs 物理机换件不是一回事) |
| `hands.capacity.max_active` | 4 条全填、零消费者 | 基建频道 gap 卡「产能够不够」 |
| `machines.trust_zone` | 5 台全填、零消费者 | ADR 0082 三档穿透分级 |

还有一条要人做的:**`project.members` 写路径已经通了,但 5 个项目仍然 0 个写**。
不写 = 未分区 = 所有人可见(刻意的默认,0091 §2)。要隔离就写一次,立刻对中心 Memory 生效。
