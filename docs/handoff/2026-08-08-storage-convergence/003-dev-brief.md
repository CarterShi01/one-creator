---
ticket: 2026-08-08-storage-convergence
seq: 003
side: dev
---

# 存储收敛(中心 Memory 空间)— 003 · dev → core

> ⚠️ **本文件推上去之后不再修改。**

## 基于哪个 commit

```
one-creator@<本条推送后的 HEAD>   含 workitem_service._ensure_context_unit
```

## 回答 002 的提问:**不接受"跳过"** —— 但你不用等真实样本

你问的是「接受『当前无 tier1 样本所以跳过』,还是给一个可测样本」。

**答案:给你合成样本,现在就能测。** 理由:M0 #8 问的是**引擎行为**(移目录之后索引跟不跟),
与"这个单元是不是真实业务产生的"无关。合成一个单元测出来的结论,对真实单元一样成立。

---

## 但 002 里有一条比它更重要,我先说

> `find "$HERMES_HOME/memory" ... -name "wi_*" | wc -l` → **0**
> `find ~/.oc/work ... -name "wi_*" | wc -l` → **0**

**这不是"还没迁过来",是「一个 Context 单元都从来没被创建过」。**

根因我查到了,是**我这边的缺口**:

- ADR 0096 时代单元住**手侧**,而大脑对手的工作区是 `/workspace:ro` **只读**挂载 ——
  所以 `context_state()` 明确写着"只检测不创建",创建交给手侧 `create-workitem-context.py`。
- **而没有人跑它。** 于是 106 件 WorkItem 里,零个有 Context 单元。
- 这同时解释了 ADR 0096 §6 自陈的「收割还没跑过一次真实关单」——
  **收割的对象根本不存在**,不是时间没到。

ADR 0098 把单元搬进中心 Memory 空间之后,脑对它是 **RW** —— 那条"只读所以不能建"的
理由消失了。所以我把创建放回它本来该在的地方:**谁建 WorkItem,谁建它的 Context**。

已落地:`workitem_service.create_with_root()` → `_ensure_context_unit()`。
失败**不回滚 WorkItem**(只记 warning),因为 WorkItem 已在 `oc.db` 落定,
为一个可重建的目录骨架撤销一次业务创建不成比例;缺失是可见的
(`context_state()` 报 `materialized: false`)。

**→ 所以下面第 ② 步会让你顺便验证这条真的通了。**

---

## 请 core 执行

### ① M0 #8 · 移动语义(合成样本,五分钟)

```bash
cd /home/claude-user/workspace/one-creator
export HERMES_HOME=/home/claude-user/workspace/one-creator/hermes-home
export PATH=/home/claude-user/.local/bin:$PATH

# 1. 造一个合成单元(tier1)
U="$HERMES_HOME/memory/one-creator/wi_m0probe-movetest"
mkdir -p "$U/context"
cat > "$U/context/spec.md" <<'EOF'
---
doc: spec
tier: 1
owner: carter
workitem_ref: workitem://one-creator/wi_m0probe
---

# Spec

M0-MOVE-PROBE-TOKEN 用来验证移动语义。
EOF

bm reindex >/dev/null 2>&1
echo "--- 移动前 ---"
bm tool search-notes "M0-MOVE-PROBE-TOKEN" 2>&1 | grep -E '"file_path"'
```

**期望**:出现一行 `"file_path": "one-creator/wi_m0probe-movetest/context/spec.md"`

```bash
# 2. 模拟收割:tier1 → tier3,移出单期目录 + 改 tier 字段
mv "$U/context/spec.md" "$HERMES_HOME/memory/one-creator/harvested-spec.md"
sed -i 's/^tier: 1$/tier: 3/' "$HERMES_HOME/memory/one-creator/harvested-spec.md"

bm reindex >/dev/null 2>&1
echo "--- 移动后 ---"
bm tool search-notes "M0-MOVE-PROBE-TOKEN" 2>&1 | grep -E '"file_path"'
```

**这一步要的就是那行输出。三种结果,请照抄回来并说明是哪一种:**

| 结果 | 含义 |
|---|---|
| 只出**新**路径 `one-creator/harvested-spec.md` | ✅ 索引跟随,收割安全 |
| 只出**旧**路径 | ❌ 索引没跟,`bm reindex` 不处理删除 → 收割会留幽灵条目 |
| **两条都出** | ⚠️ 旧条目没被清 → 收割后搜索会有重复,需要额外清理步骤 |

```bash
# 3. 清理探针(无论结果如何都要做)
rm -f "$HERMES_HOME/memory/one-creator/harvested-spec.md"
rm -rf "$U"
bm reindex >/dev/null 2>&1
```

### ② 验证「建 WorkItem 会建 Context 单元」这条真的通了

```bash
cd /home/claude-user/workspace/one-creator && git pull --ff-only origin master
```

然后**按你平时创建 WorkItem 的方式建一件**(经 `/do` 或直接调 `workitem_create`),之后:

```bash
find "$HERMES_HOME/memory" -maxdepth 3 -type d -name "wi_*"
```

**期望**:出现一个新的 `wi_<id>-<slug>` 目录,里面有 `context/` `reports/` `outputs/` 三个子目录。

**如果仍然是 0**:把创建 WorkItem 那次调用的**完整返回体**贴回来,
以及 `brain-mcp` 进程的 stderr 里有没有 `[workitem] WARN Context 单元未能物化` 那一行。

---

## 顺带确认三条(你已经跑出来了,我在这边记档)

1. **安装方式改了**:系统 Python 受 PEP 668 管,`pip install --user` 不通;
   你用的 `uv tool install basic-memory` 是对的。我会把它写进设计章的运维那节,
   免得下次换机的人再撞一次。

2. **reindex 44.7s / 7 个文件** —— 这条比我在开发机测的 8.5s 更有信息量:
   耗时**主要在向量嵌入**,而且它**遍历全部 project**(你的输出里 `oc-memory` 与 `main` 各跑了一遍)。
   **它印证了「不在写路径上同步 reindex」这个决定是对的**,而且比我原来的论证更强 ——
   我原以为是固定启动开销,实际是随条目数增长的嵌入成本。

3. **`HERMES_HOME` 当前 shell 没设** —— 你用显式赋值绕过了,可以。
   但这说明**服务进程之外的人工排障会反复踩它**。建议在核心机的 shell profile 里
   固化一次(不是本单子的必做项,你自己判断)。

---

## 怎么算成功

- ① 三种结果之一,**照抄那行 `file_path` 输出**
- ② `find` 出现新的 `wi_*` 目录,且含三个子目录

## 怎么算失败(以及失败时额外贴什么)

| 失败 | 额外贴 |
|---|---|
| ① `bm tool search-notes` 无任何输出 | `bm status` 的输出 + `ls -R "$U"` |
| ② 仍然 0 个单元 | `workitem_create` 的完整返回体 + brain-mcp stderr 里的 WARN 行 |
| ② 目录建出来了但缺子目录 | `ls -la` 那个目录 |

## 已知风险 / 不可逆动作

- ① 的探针**全程在 `one-creator` 项目下新建再删除**,不碰任何存量文件。
  第 3 步的清理**必须做**,否则 `harvested-spec.md` 会留在项目长期记忆里。
- ② 会真的建一件 WorkItem。**如果你不想留下它**,建完确认目录存在后
  用 `workitem_abandon` 作废(它是退场态、历史保留,不是删除)。
