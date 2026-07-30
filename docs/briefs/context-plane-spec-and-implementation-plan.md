# Context 平面 —— 一级模块化与承载注册表实施计划

> **状态:C0 冻结结论已定;C1 骨架进行中;C2 起未开始。**
>
> **给谁**:逐阶段实施的 architect/dev。本文负责「怎么落」;架构与不变量的权威是
> [`docs/design/context-plane.md`](../design/context-plane.md),决策增量是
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
| 10 | `docs/design/idp-standards-layer.md` | §1 分层图 · §3 · §5 分发模型 ×9 处 | **canon,需重划边界** | C4 |
| 11 | `docs/design/onboarding.md:51` · `team-layout.md:98` | 路径引用 | 设计章 | C4 |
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

## 4. C2 — 中央源迁移(含 submodule 手术)

### 顺序(严格,错序会丢 submodule)

1. `git submodule deinit -f idp-standards/records/reference/{spec-kit,bmad}`
2. `git mv idp-standards/records/<各子项> context/<对应位置>`(**用 `git mv` 保 rename 检测,不要 cp+rm**)
3. 手改 `.gitmodules` 的两条 `path`(section 名保持稳定,只改 path)
4. `git submodule sync` → `git submodule update --init` → 确认两个镜像回来且 ref 未变
5. `rm -rf .git/modules/idp-standards`(旧 modules 目录残留)——**先确认 4 已绿再删**
6. 删空壳 `idp-standards/`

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

⚠️ `context-ops/` 内的脚本**保持原文件名**(`validate-adr.py` 等):它们会被 install 原样拷进项目,
改名 = 已装项目 CI 断链(C0 第 8 条)。

### 门

- `git submodule status` 两条均在新路径且 sha 未变。
- 迁移前后各跑一次 install 到 throwaway 项目,`diff -r` 产物**逐字节等同**。
- 全部 C1 门重跑一遍仍绿。

---

## 5. C3 — 分发与 oc-init(双名过渡)

- `install-records.sh` 保留为**薄转发壳**(`exec …/install-context.sh "$@"` + 一行弃用提示),
  过渡期至少一个部署周期。
- `oc-init.sh:130` 改指新路径。
- `context/materialize/ci/adr-validate.yml` 模板内容不变(项目侧文件名不变)。
- **门**:`oc-init` 端到端在 throwaway 项目绿;旧脚本名调用仍成功且打出提示。

---

## 6. C4–C6 — 收口与消费

### C4 引用面收口
破坏面清单 #3–#12 逐条改。重点是 **#10 `idp-standards-layer.md` 的 canon 重划**:
分发模型/paved-road/装 vs 跑留在原章(canon 从 `doc-standard` 保持不变),
上下文体系部分改为 `canon_ref: context` 指向本次新章 —— **两章都不得同时自持 canon**。
**门**:`validate-adr.py` 的 canon 唯一性检查绿;`validate_roster.py` 绿。

### C5 brain-mcp 消费 carriers
`context_reader.py` 的 scheme 白名单改为 `import context.api`;`repo://` 从「仅 artifact part 内可解」
提为一等 scheme(仍走 `_safe_file` + 项目可见性)。未注册 scheme 与不可见对象**返回同一 `not_found`**。
**门**:现有 `context_read` 用例零回归;新增「未注册 scheme → not_found 而非报错」红绿例。

### C6 semantic cards + Cockpit
新增 `brain-mcp/projection/semantic/cards/context/` 命名空间(概念:carrier / records 两面 / 积分边 / 三横切);
`context/.gen/context-protocol.v1.json` 出契约;Cockpit 对象页加「上下文」段。
**门**:handbook 编译四件套绿;Cockpit 侧无手编类型。

---

## 7. 进度(就地勾)

- [x] **C0** 冻结结论 + ADR 0080 + `docs/design/context-plane.md`
- [ ] **C1** `context/` 骨架 + `carriers.yaml` + `api.py` + validator
- [ ] **C2** 中央源迁移(submodule 手术)
- [ ] **C3** 分发与 oc-init 双名过渡
- [ ] **C4** 引用面收口 + canon 重划
- [ ] **C5** `context_read` 消费 carriers
- [ ] **C6** semantic cards + Cockpit 契约

## 8. 已知风险

| 风险 | 触发 | 缓解 |
|---|---|---|
| submodule 迁移丢镜像 | C2 步骤错序 / 提前删 `.git/modules` | 严格按 §4 顺序;第 5 步前必须先看到第 4 步绿 |
| 两个真相源并存 | C1 与 C2 之间中断 | C1 刻意不搬文件,注册表指旧路径;中断态仍单源 |
| 已装项目 CI 断链 | `context-ops/` 脚本被顺手改名 | C0 第 8 条 + C2 门的逐字节 diff |
| canon 争夺 | C4 两章同时自持 canon | validator 的 canon 唯一性检查会红;改前先跑 |
| ADR 正文出现历史路径 | 迁移后回看旧 ADR | **刻意接受**;append-only 优先,解释由 0080 + 设计章承担 |
