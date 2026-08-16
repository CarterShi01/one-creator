# Context 平面 —— 一级模块化与承载注册表实施计划

> **状态:one-creator 侧 C0-C6 已全部落地。**(C3 并入 C2 一次提交)
> 剩下的只有 **oc-cockpit 侧消费**,见 §6 末尾的交接清单 —— **另起单子**。
>
> **给谁**:逐阶段实施的 architect/dev。本文负责「怎么落」;架构与不变量的权威是
> [`docs/design/2-interfaces/context.md`](../design/context-plane.md),决策增量是
> [ADR 0080](../adr/0080-context-plane-first-class-carriers-registry.md)。冲突时 canonical 优先。
>
> **范围**:本轮只动 `one-creator`。`oc-cockpit` 侧(C6)在 `.gen` 契约稳定后另起单子。
> 每个 Phase 单独 commit、过门才进下一个;**不得把注册表新增、中央源迁移与消费侧切换混进一个提交**。

---

## 0. C0 冻结结论(不再重开的十条)

1. **Context 是横切面(plane),不是第六域(海拔)**;五域与它正交。
2. **不新增 Cockpit 第六频道**;消费面是各对象页里的一段(与 evidence 同级)。
3. `context/core/carriers.yaml` 是**承载出生控制**与 **`context_read` 合法 scheme** 的单一真相源。
4. **records 收编不推翻**:ADR 0049 D1 继续有效;`genres.yaml` 降为 records carrier 的文种子注册表。
5. **知识面六文种与 ADR 0057/0061 的全部规则零改动。**
6. **目录形状照抄五域**(`core/` · `materialize/` · `.gen/` · `context-ops/` · `api.py`),零发明。
7. **三层分离(ADR 0069)**:`context/` 只装声明;实例留项目;运行态留 `brain-mcp/`。
8. **项目侧 runtime 路径与文件名不改名**(`docs/adr/scripts/validate-adr.py` 等),迁移只动中央源。
9. **`idp-standards/` 伞目录退役**;「装 vs 跑」边界由 `context/materialize/install/` 承担。
10. **本轮不碰**:`card:` 字段、故事↔WorkItem 映射、WorkItem 命名迁移、能力矩阵。

---

## 1. 破坏面清单(迁移前必须逐条认领)

`idp-standards/records/` 的入边全集(2026-07-30 实测)。**ADR 正文里的历史路径刻意不改**
(append-only 纪律优先,由 ADR 0080 与设计章承担「现在叫什么」的解释)。

| # | 引用方 | 位置 | 性质 | 处置 Phase |
|---|---|---|---|---|
| 1 | `.gitmodules` | `[submodule "idp-standards/records/reference/spec-kit"]` · `…/bmad` | **submodule 路径,最高风险** | C2 |
| 2 | `team/materialize/install/oc-init.sh` | `:130` 调 `install-records.sh` | 关键路径 | C3 |
| 3 | `team/materialize/model/validate_roster.py` | 双 `sources.yaml` 靶(ADR 0061 ⑥) | CI 会红 | C4 |
| 4 | `team/core/skills/learn-from-spec-kit.md` · `learn-from-bmad.md` | miner 源路径 ×多处 | prompt 承重 | C4 |
| 5 | `team/core/skills/write-spec.md` | 模板位置提示 | prompt | C4 |
| 6 | `team/core/skills/write-{prd,design-doc,adr-from-decision}.md` | 「由 install-records.sh 装入」 | prompt | C4 |
| 7 | `infra/core/components.yaml:305` · `infra/README.md:29` | `records-sweep` 机制 recovery 文案 | 声明 | C4 |
| 8 | `brain-mcp/registry/records_sweep.py:54` | 提示串「install-records 补装」 | 文案 | C4 |
| 9 | `workflows/scripts/install-workflow.sh:3` | 注释「与 install-records.sh 同范式」 | 注释 | C4 |
| 10 | `docs/design/7-selfcheck/selfcheck.md` | §1 分层图 · §3 · §5 分发模型 ×9 处 | **canon,需重划边界** | C4 |
| 11 | `docs/design/3-surfaces/surfaces.md:51` · `team-layout.md:98` | 路径引用 | 设计章 | C4 |
| 12 | `.github/workflows/adr-validate.yml:1` | 注释指模板真相源 | 注释 | C3 |
| 13 | `idp-standards/records/**` 自引用 | schema `$id` · README · genres 注释 · sources.yaml 头 | 自身 | C2 |
| 14 | `docs/adr/00{01,19,22,26,28,30,49,57,61}*.md` | 历史路径 | **append-only,不改** | — |
| 15 | `docs/research/adr-as-code.md` | 历史路径 | 已去锚定档,不改 | — |

**破坏面收敛的关键**:项目侧安装产物(`<proj>/docs/adr/**` 与 `.github/workflows/adr-validate.yml`)
**路径与文件名一律不变** → 已装项目零改动即可继续绿。迁移只是中央源换家。

---

## 2. 阶段依赖图

```text
C1 骨架 + carriers 注册表 ──▶ C2 中央源迁移 ──▶ C3 分发与 oc-init ──▶ C4 引用面收口
  (纯新增,零风险)              (submodule 手术)     (双名过渡)          (含 canon 重划)
                                                                            │
                                        C5 brain-mcp 消费 carriers ◀────────┘
                                                    │
                                        C6 semantic cards + Cockpit 契约
```

**C1 与 C2 之间刻意留缝**:C1 落地后 `carriers.yaml` 已可被 import,而 records 仍在旧家;
此时 `carrier: records` 的实现指针指向 `idp-standards/records/`,C2 完成后改指 `context/`。
**注册表先立、搬家在后**,这样任何一步中断都不会让仓库处于两个真相源并存的状态。

---

## 3. C1 — 骨架 + 承载注册表(纯新增,零风险)

### 落什么

| 件 | 路径 | 说明 |
|---|---|---|
| 承载注册表 | `context/core/carriers.yaml` | 五条承载(§设计章 §2.2) |
| 注册表 schema | `context/core/carriers.schema.json` | `additionalProperties:false`,闭集枚举 |
| 唯一读门 | `context/api.py` | `carriers()` · `carrier_refs()` · `read_schemes()` · `get_carrier()` · `validation_errors()` |
| 验收 | `context/context-ops/validate_carriers.py` | `--selftest` 带红绿例 |
| 门面 | `context/README.md` · `context/__init__.py` | |

### 不落什么(C1 明确不做)

- 不搬任何 records 文件 · 不改 `install-records.sh` · 不改 brain-mcp · 不改任何 skill。
- `carrier: records` 的 `authority` 暂指旧路径,C2 改。

### 门(全绿才进 C2)

```bash
python context/context-ops/validate_carriers.py --selftest   # rc=0,红绿例齐
python context/context-ops/validate_carriers.py              # rc=0
python -c "import context.api as a; print(sorted(a.read_schemes()))"
python docs/adr/scripts/validate-adr.py docs/adr             # rc=0(新 ADR + 新设计章过校验)
python docs/adr/scripts/selftest_doc_lifecycle.py            # PASS
python docs/adr/scripts/gen-adr-index.py docs/adr && python docs/adr/scripts/gen-design-index.py docs/design
git diff --exit-code -- docs/adr/README.md docs/design/README.md   # 索引已刷新
```

---

## 4. C2 — 中央源迁移(实际执行记录)

> ⚠️ **与原计划的两处偏离(已执行,记在这里)**:
> ① **C3 并入 C2**。安装器路径修复与 `oc-init.sh` 改指**不可分割** —— 分两个提交会留下
> 一个 `oc-init` 指向不存在路径的中间态。
> ② **submodule 手术比预期简单**:实测全仓 submodule **从未初始化**(`git submodule status` 全 `-` 前缀、
> 目录空、`.git/modules` 不存在)→ **不需要 deinit,也不需要删 `.git/modules`**(后者在主 repo 的
> git dir 里、为所有 worktree 共享,该步存在真实误删风险)。实际只需 gitlink 搬家。

### 实际顺序

1. 非 submodule 文件用 `git mv` 搬(保 rename 检测,不要 cp+rm)。
2. `git mv` 对**未初始化**的 submodule 会半途失败:它先改了 `.gitmodules` 再 `git add`,
   而 git 自己写的 `.gitmodules` 是 LF → 撞 `core.safecrlf` 报
   `fatal: LF would be replaced by CRLF`。**改用索引 plumbing**:
   ```
   sha=$(git ls-tree HEAD <old> | awk '{print $3}')
   git update-index --add --cacheinfo 160000,$sha,<new>
   git rm --cached <old>
   ```
3. 手改 `.gitmodules`:**section 名与 path 一起改**(原计划只改 path;因为没任何 submodule 已初始化,
   改 section 名零风险,而留着 `idp-standards/...` 的 section 名就是新的 rot)→ 转 CRLF → `git add`。
4. 删空壳 `idp-standards/`(先确认 `find -type f` 为 0)。

> 🔴 **实际踩到的坑(必看)**:第 2 步对**两个** submodule 循环执行时,`bmad` 的新 gitlink 被后一句
> `git rm --cached <old>` 连带清掉了 —— 结果 `.gitmodules` 还声明着 `context/reference/bmad`,
> 但**树里没有这个 gitlink**,而 `git commit` 不会报错。
> **必须加这道验收**(不加就静默丢一个 submodule):
> ```
> declared=$(git config -f .gitmodules --get-regexp 'submodule\..*\.path' | cut -d' ' -f2 | sort)
> intree=$(git ls-tree -r HEAD | awk '$1==160000 {print $4}' | sort)
> diff <(echo "$declared") <(echo "$intree")   # 必须无差异
> ```
> 修法:`git update-index --add --cacheinfo 160000,<原sha>,<新路径>`(sha 先与 `origin/master` 核对)。

### 目录对应

| 旧 | 新 |
|---|---|
| `idp-standards/records/genres.yaml` | `context/core/genres.yaml` |
| `idp-standards/records/schema/*.json` | `context/core/*.schema.json` |
| `idp-standards/records/templates/` | `context/materialize/templates/` |
| `idp-standards/records/ci/` | `context/materialize/ci/` |
| `idp-standards/records/scripts/install-records.sh` | `context/materialize/install/install-context.sh` |
| `idp-standards/records/scripts/{validate-adr,gen-*,selftest_*}.py` | `context/context-ops/`(**文件名不变**) |
| `idp-standards/records/reference/` | `context/reference/` |

### 路径假设修复(搬完必须同提交做,否则安装器整个断)

| 件 | 改什么 |
|---|---|
| `context-ops/validate-adr.py` | 7 个 `find_*` 收成一个 `_candidates()`,候选顺序 = env → `../core/`(**新源布局**)→ `../schema/`(旧源布局,留着兼容)→ `../`(**安装布局,别动**)→ 同目录 → 裸名 |
| `context-ops/validate-adr.py` | 路径锚点正则的顶层目录白名单加 `context\|goal\|project\|task` |
| `materialize/install/install-context.sh` | `HERE` 从 `../` 改成 `../../`(= `context/`),新增 `CORE/TPL/CI/OPS` 四个变量;**项目侧输出路径一字未改** |
| `reference/sync-source.sh` | `ROOT` 从 `../../..` 改成 `../..`;submodule 路径前缀改 `context/reference/` |
| `core/carriers.yaml` | `genres_ref` → `context/core/genres.yaml` |

### 门(实测结果)

⚠️ 原计划写的“产物**逐字节等同**”不可能达成 —— 有 4 个文件是本次**有意修改**的。
正确的门 = **目录树与文件名集合完全相同，内容差异仅限于有意修改的那几个**。

| 门 | 结果 |
|---|---|
| 新/旧安装器各装一个 throwaway 项目 | 两边 rc=0 |
| 文件列表 diff | **TREE IDENTICAL** |
| 内容 diff | 仅 7 处:`adr-validate.yml`、`genres.yaml`、`product-doc.schema.json`、`scripts/validate-adr.py`、`scripts/gen-adr-index.py`(以上五个=有意修改)+ `docs/adr/README.md`、`docs/design/README.md`(生成物,随上面变) |
| 旧名转发壳 | rc=0 且产物与新名**完全一致**,带弃用提示 |
| 双布局 validator | 安装布局 rc=0 · 新源布局 rc=0(同一份 79 ADR) |
| 回归 | `selftest_doc_lifecycle` PASS · `validate_roster` PASS · `records_sweep --selftest` PASS · `validate_carriers` 绿 |
| submodule | `context/reference/{spec-kit,bmad}` sha 未变(`bba473c` / `ce65425`) |

> 💡 **顺手抳到的旧 rot**:路径锚点白名单加了 `task` 后,`docs/design/1-citizens/workitem.md` 里
> `task/backends.yaml` 被报为死锚点(warn,非阻塞)。属 task-plane 自己的遗留,本轮不代修。

---

## 5. C3 — 分发与 oc-init(**已并入 C2 完成**)

- ✅ `install-records.sh` 保留为**同目录薄转发壳**(`exec …/install-context.sh "$@"` + 弃用提示),
  过渡期至少一个部署周期。注意旧**路径**不保留(整个 `idp-standards/` 已删);保留的只是旧**名字**。
- ✅ `oc-init.sh:130` 与失败提示均改指 `context/materialize/install/install-context.sh`。
- ✅ `context/materialize/ci/adr-validate.yml` 内容不变(项目侧文件名不变),只改了首行注释。

---

## 6. C4–C6 — 收口与消费

### C4 引用面收口 + canon 重划(**已完成**)
已改:`validate_roster.py`(双 sources.yaml 靶 + genres 靶)· 6 个 write-*/learn-from-* skill ·
`records_sweep.py` · `infra/core/components.yaml` + `infra/README.md` · `workflows/scripts/install-workflow.sh` ·
`docs/design/{onboarding,team-layout,README}.md` · `docs/TODO.md` · `.github/workflows/adr-validate.yml`。
`docs/design/7-selfcheck/selfcheck.md` 的**现状陈述**(§1 分层图/§3/§5 分发模型/关键不变量)已改;
§7 实施订存日志(✅ 勾选项)**保留作历史不改写**,D7 已标删除线 + “已被 ADR 0080 取代”。

**canon 重划的结论:两个 canon 并存,不合并也不搬家。**

| 问题 | 章 | canon |
|---|---|---|
| 承载体系 / 方向轴 / 注册表 / 读门 | `context-plane.md` | `context` |
| 声明→install→进项目 / 装 vs 跑 / 分发模型 | `idp-standards-layer.md` | `doc-standard` |
| **records 文种机制**(§3/§10/§11) | `idp-standards-layer.md` | `doc-standard` |

⬆️ 第三行是有意为之:那些 `§N` 章节号被 schema 描述、6 个 write-* skill 和若干
**append-only 的 ADR 正文**引用 —— 搬 = 成批锚点失效,而 ADR 那部分改不了。
故取**物理不动 + 两章各写一张边界表**(`context-plane.md` §1.2 与 `idp-standards-layer.md` 顶部 banner)。
`context-plane.md` 同时从 `draft` 翻为 `current`。
**门**:`validate-adr.py` canon 唯一性绿(两个 slug 各持一篇 current,无争夺)。

### C5 `context_read` 消费 carriers(**已完成**)

| 改动 | 位置 |
|---|---|
| 新增 `context_api()` 域读门加载器(别名 `oc_context_api`,避开 brain 自己的扁平 `native/context`) | `brain-mcp/_repo.py` |
| `registry_schemes()` → `_repo.context_api().read_schemes()` | `context_reader.py` |
| `read()` 的 if/elif 链 → **注册表门控的 handler map** | `context_reader.py` |
| `repo://` 从“仅 Artifact part 内可解”升为**顶层 ref**(复用同一解析器 → 同一套可见性 + 穿越防护) | `context_reader.py` |
| `carrier_schemes=` 可注入(仅为 selftest 证明 fail-closed;生产传 None) | `ContextReader.__init__` |

**三条 fail-closed 语义**(selftest 逐条有例):
1. 注册表**未声明**的 scheme(如 `catalog://`)→ `not_found`
2. 注册表声明了但 reader **未实现**(如 `status: planned` 的承载)→ `not_found`,**绝不炸**
3. 注册表**本身取不到** → `ContextReadError` 响亮报错 —— 部署故障不得伪装成“什么都没有”

**门**:`selftest_context_read.py` 两段全 PASS(原有用例零回归 + 9 条新断言);
`selftest_layering.py` 绿(三层纵切不变量未被新 import 破坏)。
**全量回归**:`brain-mcp/tests/selftest_*.py` 全跑 → 11 fail;
**同一套在 `origin/master` 基线上跑出完全相同的 11 fail**(本机无 `hermes_cli`/hermes-home fixture + Python 3.8)→ **零回归**。

### C6 semantic cards + 生成契约(**one-creator 侧已完成**)

| 件 | 落点 |
|---|---|
| 3 张 Semantic Card | `brain-mcp/projection/semantic/cards/context/concept.context.{context-plane,carrier,records}.yaml` |
| 新 domain `context` | `compiler/model.py` 的 `DOMAINS` + `schema/semantic-card.schema.json`(第 9 个) |
| 生成契约 | `context/.gen/context-protocol.v1.json`(带 `contractSha256`) |
| 生成器 | `context/materialize/compile/gen-contracts.py`(照抄 task 域形制,带 `--check`) |
| CI | 新增 `.github/workflows/context-validate.yml`;`brain-mcp-selftest.yml` 的 paths 加 `context/**` |

**为什么新增 domain 而不是塞进 `memory`**:`memory` 域已经装着 memory/runlog/**artifact**
(artifact 并不是 memory)—— 那个枚举值本身就名不副实。但**不改名不搬家**:既有卡 id
`concept.memory.*` 被 relations 与 Cockpit 内容寻址 hash 引用,改 = 跨仓破坏。故取**加一个新域、
旧卡原地不动、用 relations 把图接上**(`concept.context.carrier` 的 `contains` 列出四个承载)。

**契约是构造式白名单**:`authority` / `genres_ref` / `note` 刻意不出(内部落点与内部文档指针)。
红防线断言已**反证非空跑**:故意造一份含 `authority` 的投影 → 断言当场抓到;真契约 → 干净。

**门**:`validate.py` 30 卡 · `build.py --check` 绿 · `inventory.py --check` 绿 ·
`selftest_handbook.py` 30 卡 · `validate_carriers.py --selftest` 21 例 · `gen-contracts.py --check` 绿。

> 💡 顺手修了 C1/C2 遗留:新增 `docs/design/2-interfaces/context.md` 使 `inventory.json` 漂了(它枚举
> `docs/design/` 章节),本轮重生并提交。**改设计章节要记得刷 inventory** —— 它不在 adr-validate 的门里。

### 交接清单 → oc-cockpit(另起单子)

1. `contract/semantic.ts` 的 `SEMANTIC_DOMAINS` 加 `"context"`。
   ⚠️ 它**只是 TS 类型、无运行时校验**(已逐仓确认)→ core 先发不会炸线上,但不补就是 rot。
2. 新增 `contract/context.ts`,**从 `context/.gen/context-protocol.v1.json` 生成而非手编**。
3. 对象页加「上下文」段(与证据同级)—— **不加第六频道**(C0 第 2 条)。
4. 部署顺序恒为 **core 先、Cockpit 后**。

---

## 7. 进度(就地勾)

- [x] **C0** 冻结结论 + ADR 0080 + `docs/design/2-interfaces/context.md`
- [x] **C1** `context/` 骨架 + `carriers.yaml` + `api.py` + validator
- [x] **C2** 中央源迁移(gitlink 搬家 + 路径修复 + `idp-standards/` 退役)
- [x] **C3** 分发与 oc-init 双名过渡(并入 C2)
- [x] **C4** 引用面收口 + canon 重划(两 canon 并存 + 两张边界表)
- [x] **C5** `context_read` 消费 carriers + `repo://` 升一等 ref
- [x] **C6** semantic cards + `.gen` 契约 + CI(one-creator 侧);**oc-cockpit 侧另起单子**

## 8. 已知风险

| 风险 | 触发 | 缓解 |
|---|---|---|
| ~~submodule 迁移丢镜像~~ | 已解除:全仓 submodule 从未初始化,只搬 gitlink | — |
| Windows 检出的 `.sh` 是 CRLF,WSL bash 直接跑会报 `set: pipefail: invalid option name` | 在本机验证 install | 先把源树 `cp` 到 `/tmp` 并 `sed -i 's/\r$//'` 再跑(这是 Windows 检出产物,不是迁移回归) |
| 两个真相源并存 | C1 与 C2 之间中断 | C1 刻意不搬文件,注册表指旧路径;中断态仍单源 |
| 已装项目 CI 断链 | `context-ops/` 脚本被顺手改名 | C0 第 8 条 + C2 门的 TREE IDENTICAL |
| canon 争夺 | C4 两章同时自持 canon | validator 的 canon 唯一性检查会红;改前先跑 |
| ADR 正文出现历史路径 | 迁移后回看旧 ADR | **刻意接受**;append-only 优先,解释由 0080 + 设计章承担 |
