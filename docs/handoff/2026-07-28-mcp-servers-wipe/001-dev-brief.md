---
ticket: 2026-07-28-mcp-servers-wipe
seq: 001
side: dev
---

# project-learner 物化后跑不起来 — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 一句话

物化器给**未绑 MCP 的角色**写出 `mcp_servers: {}`,而 install-team 合并这个键用的是
**整体替换**而非 merge —— 空映射把 profile 原生 `config.yaml` 的 `mcp_servers`**整个抹掉**。
**22 个角色**中招,project-learner 只是刚好被你跑到的那个。

## 根因(两处叠加,缺一不成灾)

**① 生成器漏了防护** —— `team/materialize/compile/hermes/gen-profiles.py`

同一个函数里 `toolsets` 和 `agent.disabled_toolsets` 都做了"非空才写",注释原文:

> `★toolsets 非空才写(规则#3 全开);空列表 = 规则#1「只给列的」= 零工具陷阱 → 省略 key。`

**唯独 `mcp_servers` 是无条件写**。project-learner 按 ADR 0075 的能力闸就是不绑任何
MCP(`resolve_resources() == {}`,**设计如此**),于是产出 `mcp_servers: {}`。

**② 合并语义是替换不是 merge** —— `team/materialize/install/install-team.sh:87-90`

```python
if 'model'       in ov: cfg.setdefault('model',{}).update(ov['model'])   # ← merge
if 'mcp_servers' in ov: cfg['mcp_servers'] = ov['mcp_servers']           # ← 整体替换
if 'agent'       in ov: cfg.setdefault('agent',{}).update(ov['agent'])   # ← merge
```

**为什么 team-builder 没事**:它绑了 `team-ops`,产出的是实体映射,替换替上去的是对的内容 ——
它恰好落在盲区外。**是对比它才看出来的。**

## 基于哪个 commit

```
one-creator@79ec84c    fix(materialize): mcp_servers 非空才写
```

> ⚠️ master 上还有一批**在途的 `dumper/` → `brain-mcp/` 重构**未提交(dev 侧工作区里),
> 本次修复是 **path-scoped 单文件提交**,与那批重构无关、不冲突。

## 请 core 执行

```bash
cd ~/workspace/one-creator          # 按核心机实际路径
git pull --ff-only

# ── ① 先取证:被抹之前长什么样(★在重装之前做,否则 bak 会被覆盖)
for r in project-learner cto ambient-officer researcher team-consult; do
  echo "=== $r ==="
  echo "--- 现状 config.yaml ---"
  grep -A5 'mcp_servers' ~/.hermes/profiles/$r/config.yaml 2>/dev/null || echo '(无此键)'
  echo "--- 上次安装前的备份 ---"
  grep -A5 'mcp_servers' ~/.hermes/profiles/$r/config.yaml.bak-install 2>/dev/null || echo '(无备份/无此键)'
done

# ── ② 重生成 + 重物化
python3 team/materialize/compile/hermes/gen-profiles.py
bash    team/materialize/compile/views/gen-team.sh
bash    team/materialize/install/install-team.sh

# ── ③ 验:未绑 MCP 的角色不该再出现这个键
grep -c 'mcp_servers' team/.gen/profiles/project-learner/config.overrides.yaml   # 预期 0
grep -c 'mcp_servers' team/.gen/profiles/team-builder/config.overrides.yaml      # 预期 ≥1(对照组)

# ── ④ 复现原始故障
hermes -p project-learner chat -q "跑一次全组合体检,告诉我最该处理的三件事" --quiet
```

## 怎么算成功

1. **③ 两条 grep**:project-learner = `0`,team-builder ≥ `1`。
   （dev 侧实测:写出空 `mcp_servers` 的角色 **22 → 0**;保留实体的 **15 个一个没少**;`validate_roster` PASS。）
2. **④ 不再复现你遇到的那个报错**,project-learner 能正常起来并回话。
3. `~/.hermes/profiles/project-learner/config.yaml` 里**不再有** `mcp_servers: {}`
   （要么这个键不存在,要么是它本该有的内容 —— 见下方风险①）。

## 怎么算失败(以及失败时请额外贴什么)

- **④ 仍然报同样的错** → **这说明我诊断错了或只对了一半**。请贴:
  - `hermes -p project-learner chat ...` 的**完整报错**(这是我一直没拿到的东西,见下方"我不确定的地方")
  - `cat ~/.hermes/profiles/project-learner/config.yaml`
  - `cat team/.gen/profiles/project-learner/config.overrides.yaml`
- **③ 的 grep 结果不对** → 贴 `gen-profiles.py` 的完整输出 + `git log --oneline -1`。
- **别的角色反而坏了** → 贴那个角色的 `config.yaml` 与 `config.overrides.yaml`,
  并说明它在 `roster.yaml` 里绑了哪些 mcp。

## ⚠️ 我不确定的地方(请你顺手确认)

**我没有看到核心机的实际报错**,这个根因是从 team-builder / project-learner 的结构差异
**倒推**出来的。这个 bug 确定存在、确定影响 project-learner,但:

- 如果你的报错是「工具调不到 / 没有 MCP」→ **就是它**,修完即好。
- 如果报错是 YAML schema / profile 加载失败之类 → 可能**还有第二个原因**,把报错贴回来。

## 已知风险 / 不可逆动作

**① 已经被抹掉的 `config.yaml` 不会自愈 —— 这是本次最需要你判断的一点。**

修复后生成器**省略**这个键,install-team 就**不再触碰**它。所以之前被写成 `{}` 的那份
**会原样留着**。需要你用 ① 的取证结果判断:

- 若备份里也是 `{}`(说明装过 ≥2 次,备份已被污染)→ 备份没用了。
  此时要判断:**这些角色本来就该没有 mcp_servers 吗?**
  按设计**是的** —— 它们在 `roster.yaml` 里没绑任何 MCP,`hermes -p` 命令行驱动不需要 MCP 面。
  那么留着一个空的 `mcp_servers: {}` 只是冗余、不是故障 → **可以手动删掉这个键,也可以不管**。
- 若备份里有实体内容 → **说明这些角色原本确实有 MCP 面被我们抹了**,那是更严重的问题,
  请把备份内容贴回来,我重新评估(可能要在 install-team 侧加"只删 OC 管辖条目"的精细合并)。

**② 本修复的残留局限(诚实记)**:因为改成了"非空才写",
**「某角色原本绑了 MCP、后来解绑」这种变更不会再传导下去** —— 旧条目会留在 `config.yaml` 里。
这与 `toolsets` 现有的取舍一致(同一个 trade-off,仓库既有惯例),
但如果以后真出现解绑场景,得在 install-team 侧做"只删 OC 管辖条目"的精细合并。
**当前不做**,记在这里备查。

**③ 不可逆动作**:无。`git revert 79ec84c` 可整体回滚;install-team 每次合并前会存
`config.yaml.bak-install`。

## 顺带:dev 侧没做的两件事(刻意)

- **`team/.gen` 的被追踪产物没重生成**。本机重生成会抹掉 18 条 reflux 候选与 26 条
  suggestions(本机无大脑),已实测。留给核心机的 ② 步。
- **`team/.gen/hands/*/global-resources.json` 有一处既有陈旧漂移**
  (`selftest-pub-skill` 已从 `resources.yaml` 删除但产物没跟上),
  **与本次修复无关**,会在核心机 ② 步顺带收敛。
