---
doc: design
title: "team/ 重组执行落地计划 — per-file 迁移 + 引用改动 + 验收(基线 master f1d8a41)"
adrs: ["0016", "0034", "0036", "0021", "0039"]
last_reconciled: "2026-06-24"
---

# team/ 重组执行落地计划

> 配套 [`team-layout.md`](team-layout.md)(目标态设计 + 高层波次)。**本章 = 详细 per-file 执行**:每波动哪些文件、改哪行引用、CI 怎么同步、怎么验收、怎么回滚。
> **基线 = master `f1d8a41`**(并行 core-field-alignment 已落)。执行前 `git pull` 确认基线一致;若 master 又前进,重跑 §1 引用扫描核对增量。

## 0. 影响评估:并行重构不影响本设计

`22577a5..f1d8a41` 的并行工作 = **core 字段对齐三协议(Phase 1-6)**:roster descriptor 塌平 → A2A `description`;`kind/substrate/category` 移进 `labels.*`(K8s 扩展槽);顶层 `marketplaces` 移进 `hands.yaml.claude-code`;schema 封 `additionalProperties:false`;`roster_v2.py → roster_resolver.py`(别名 rv2→rres)。

**这是字段/schema 层重构,目录结构一格未动**(team/ 顶层仍 10 目录、scripts 仍 19 件)。与本计划的**目录布局重组正交**,故设计不变。只两处命名刷新(已并入 team-layout.md):
- `roster_v2` → `roster_resolver`(对上 `resolve/` 阶段)。
- `team/schema/roster.v2.example.yaml` → `roster.example.yaml`。
- 旁证:`marketplaces` 进 `hands.yaml.claude-code` = CC 专属机制归 render/cc 后端,**反而印证** render 切分;`oc-reflux-reflect.py` 被 `brain-mcp-selftest.yml` 引用 = **印证**它属 brain。

---

## 1. "什么会断" 引用依赖图(执行前必读)

迁移的全部风险集中在这张表。**A=Python import(断了报错)· B=路径常量/字符串 · C=CI · D=外部运行时**。

### A. 共享库 import(最高危)
| 库(现 `team/scripts/`) | 目标 | 被谁 import |
|---|---|---|
| `roster_resolver.py` | `materialize/resolve/` | **team 内**:manifest · projector · gen-profiles · gen-portal-view · gen-roster-view · gen-roster · equip · resource_pk · gen-handoff-roles · validate_roster · gen-team.sh(`sys.path.insert('scripts')`)<br>**跨子系统**:`brain-mcp/team_tools.py`(L41,110,222)· `brain-mcp/selftest_projector.py`(L171)· `team/team-ops/checkup.py`(L44,66,187) |
| `oc_paths.py` | `materialize/resolve/` | `gen-portal-view.py`(L23)· `team/learn/promote-learned.py`(L27-28) |
| `manifest.py` | `materialize/assemble/` | `projector.py`(L29)· `gen-profiles.py`(L28) |

> **跨子系统的 4 个 importer 全硬编码 `team/scripts`**(`brain-mcp/team_tools._team_dir()+"scripts"`、selftest_projector、checkup、promote)→ 这是迁移的命门,**§2 用 shim 兜**。

### B. 路径常量 / 字符串引用
| 位置 | 现引用 | 迁后 |
|---|---|---|
| `projector.py:33,35` | `ENGINES_F=TEAM/bridge/hands.yaml`、`BRIDGE=TEAM/bridge`;`TEAM` 由 `__file__` 上溯算 | →`materialize/render/hands.yaml`;projector 自身移到 `render/`,`TEAM` 上溯层级 +1,改算法 |
| `project.sh` | 派发 `bridge/<platform>/apply.sh` | →`materialize/render/<platform>/apply.sh`(project.sh→`render/dispatch.sh`) |
| `install-team.sh:29,33,35,134` | `$TEAM_DIR/scripts/{gen-profiles,gen-roster-view,gen-portal-view,materialize}.py` | →各自新 stage 路径 |
| `gen-team.sh:7,36,37` | `sys.path.insert('scripts')`;`scripts/{gen-roster-view,gen-portal-view}.py` | →`views/` + `resolve/` |
| `hands.yaml:109,111` | `team/scripts/cc-headless-guard.sh`、`team/scripts/cc.sh` | →`materialize/render/cc/` |

### C. CI workflow
| 文件 | 引用 | 动作 |
|---|---|---|
| `team-roster-validate.yml:11-17`(paths 触发)+ `31-50`(run) | `team/scripts/{roster_resolver,manifest,projector,gen-profiles,validate_roster,check_doc_drift,materialize,resource_pk}.py` · `team/schema/**` · `team/learn/reverse-import.py` | 全部改新路径 |
| `brain-mcp-selftest.yml:9,11` | `team/scripts/oc-reflux-reflect.py`(**陈旧**:文件实在 `team/learn/`) | 改成新 brain-mcp 路径 |

### D. 外部运行时配置(repo 外,执行时手动同步)
- **hermes-home/config.yaml cron**:reflux reflect 经 native cron `--no-agent --script team/learn/oc-reflux-reflect.py` 触发 → 迁 brain-mcp 后改 cron 的 `--script` 路径。
- **`OC_TEAM_DIR` env**:brain-mcp 读 team/ 根;**core/roster.yaml 路径不变**(core 不动),故此 env 无需改。

### E. 死件
- `project-workspace-shared.sh`:仅注释引用(`install-team.sh:176`、`projects_sync.py:8,151` 都是描述/历史)→ 无 live 调用,可删,顺手清那 3 处注释。

### F. 文档漂移面
`docs/design/` 有 10 篇引用 `team/scripts` 或 `roster_v2`(platform-projection / team-paradigm(-execution-plan) / command-surface / learning-loop / team-portal-ui / team-builder-agent / resource-model-execution-plan / team-refactor-v2-*)→ §5 批量同步(非阻塞,末波做)。

---

## 2. 共享库迁移机制(shim 三步,专治 §1.A 命门)

`roster_resolver` / `oc_paths` / `manifest` 跨 team↔brain↔team-ops↔learn 被 import。**别硬切**——对这三个库各走 shim 三步(以 `roster_resolver` 为例):

1. **迁真身 + 留 shim**:`git mv team/scripts/roster_resolver.py team/materialize/resolve/roster_resolver.py`;在旧址 `team/scripts/roster_resolver.py` 写一行 shim:
   ```python
   import os, sys
   sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "materialize", "resolve"))
   from roster_resolver import *  # noqa
   ```
   → 所有 `sys.path.insert(team/scripts)+import roster_resolver` 照活。**此刻 CI 绿。**
2. **逐 importer 改真路径**:把 4 个跨子系统 importer 的 `join(...,"scripts")` 改成 `join(...,"materialize","resolve")`(team_tools 3 处、selftest_projector、checkup 3 处、promote 的 oc_paths)。每改一处跑对应 selftest。
3. **撤 shim**:确认无人再走旧址 → `git rm team/scripts/roster_resolver.py`(此时 `team/scripts/` 已空 → 目录消失)。**CI 绿。**

> **materialize 内部互 import**:迁入 stage 子目录后,跨 stage 兄弟 import(如 `render/projector.py` import `resolve/roster_resolver` + `assemble/manifest`)用统一 bootstrap——每个 materialize 脚本顶部:
> ```python
> _MAT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # materialize/
> for _s in ("resolve", "assemble"): sys.path.insert(0, os.path.join(_MAT, _s))
> ```

---

## 3. 逐波执行(每波:文件 → 引用改动 → CI → 验收 → commit → 回滚)

> 全程在 worktree;每波一 commit;CI 套件不绿不进下一波。**波次 1-5 现在可做(零碰 core);波次 6-7 待 master 稳定**(它们重排 scripts/bridge)。

### Wave 1 — 纯清理(无 Python import 断点)
- **文件**:`git rm team/scripts/project-workspace-shared.sh`;`git mv team/scripts/{cc.sh,oc-cc.sh,cc-headless-guard.sh}` 暂存到 `team/materialize/render/cc/`(render 目录此波先建空壳放它们,或先放 `team/bridge/cc/` 等 Wave 7 一起进 render——**推荐后者**,避免 render 目录半成品)。
- **引用改动**:删死件后清 `install-team.sh:176` + `projects_sync.py:8,151` 的 3 处陈旧注释;若 cc.sh 移动,改 `hands.yaml:109,111` 的两处路径。
- **验收**:`bash team/scripts/gen-team.sh`(无副作用)+ `python3 team/scripts/validate_roster.py --regen`。
- **commit**:`refactor(team): wave1 清退役 shim + 收 CC 成本闸 shell`。
- **回滚**:`git revert`。

### Wave 2 — schema 归位
- **文件**:`git mv team/schema/manifest.schema.json team/materialize/assemble/`(Wave 6 才建 assemble → 本波先放 `core/` 暂存或并入 Wave 6);`git mv team/schema/roster.example.yaml team/core/`;`rmdir team/schema`。
- **引用改动**:`manifest.py` 读 schema 的路径常量;CI `team-roster-validate.yml:11` 的 `team/schema/**` 触发路径。
- **验收**:`python3 team/scripts/manifest.py --selftest`。
- **commit**:`refactor(team): wave2 溶解 schema/(manifest→assemble · example→core)`。

### Wave 3 — 迁出 L2 学习闭环
- **文件**:`git mv team/learn/oc-reflux-reflect.py brain-mcp/`。
- **引用改动**:`brain-mcp-selftest.yml:9,11` 路径 `team/scripts/oc-reflux-reflect.py` → `brain-mcp/oc-reflux-reflect.py`(顺手纠陈旧);**hermes-home/config.yaml cron `--script` 路径**(外部运行时,§1.D)。
- **验收**:`python3 brain-mcp/selftest_reflux.py`。
- **commit**:`refactor(learn): wave3 reflux reflect 归 brain-mcp(学习闭环=脑侧)`。

### Wave 4 — learn/ 解散(ingest 进 team-ops)
- **文件**:建 `team/team-ops/pipeline/ingest/`;`git mv team/learn/{promote-learned.py,reverse-import.py,learn-skill.py} team/team-ops/pipeline/ingest/`;`rmdir team/learn`(连 __pycache__)。
- **引用改动**:`promote-learned.py:27` 的 `join(REPO,"team","scripts")`(import oc_paths)→ 新 `materialize/resolve`(或 Wave 6 前先经 §2 shim);`/learn` 命令 spec(`bridge/commands/learn.md`)指向 learn-skill 的路径;`learning-lines.md` 文档指针;CI `team-roster-validate.yml:40` 的 `team/learn/reverse-import.py` → 新路径。
- **验收**:`python3 team/team-ops/pipeline/ingest/reverse-import.py --selftest`(若有)。
- **commit**:`refactor(team-ops): wave4 learn 反向摄取归 pipeline/ingest 站`。

### Wave 5 — discuss/ 归位
- **前置**:读 `team/discuss/oc-discuss.py` 定性(脑侧运行引擎 / 手侧脚本)。
- **文件**:脑侧→`brain-mcp/`;手侧命令载荷→Wave 6/7 的 render(spec 提升 core/skills,见 team-layout §5.3)。`rmdir team/discuss`。
- **commit**:`refactor: wave5 discuss 按定性归位`。

### Wave 6 — scripts → materialize(大步,内部 6a→6d)
建 `team/materialize/{resolve,check,assemble,render,install,views}/`,叶子先、共享库最后:
- **6a views**(叶子,无人 import 它们):`git mv` `gen-team.sh gen-portal-view.py gen-roster-view.py gen-handoff-roles.py` → `materialize/views/`;改 gen-team.sh 内 `sys.path`/`scripts/` 引用 + install-team 对 gen-*-view 的引用。验收 `bash materialize/views/gen-team.sh`。
- **6b check**(叶子 CLI):`validate_roster.py check_doc_drift.py` → `materialize/check/`;改 CI run 行。验收 `validate_roster.py --regen`。
- **6c assemble**:`manifest.py`(+ Wave 2 的 schema)→ `materialize/assemble/`;走 §2 shim(被 projector/gen-profiles import)。
- **6d resolve(命门)**:`roster_resolver.py oc_paths.py` → `materialize/resolve/`,**严格走 §2 shim 三步**(brain-mcp/team-ops/learn 都依赖);最后把 `equip.py resource_pk.py` 迁 `team-ops/recommend/`、`materialize.py`→`render/plugins.py`、`projector.py`→`render/`、`gen-profiles.py`→`render/hermes/`、`install-team.sh`→`install/`。
- **引用改动**:CI `team-roster-validate.yml` 全部 run 路径 + paths 触发;install-team 内部全部兄弟脚本路径;§2 bootstrap 注入各 materialize 脚本。
- **验收**:全 CI 套件(见 §6)。
- **commit**:每子步一 commit(`wave6a..6d`)。

### Wave 7 — bridge 物化部分 → materialize/render(合前后端)
- **文件**:`git mv team/bridge/{cc,codex} team/materialize/render/`;`hands.yaml hooks.yaml`→`render/`;`project.sh`→`render/dispatch.sh`;`oc-init.sh`→`materialize/install/`;`gen-profiles.py`(若 6d 未迁)→`render/hermes/`。
- **引用改动**:`projector.py:33,35` 的 `ENGINES_F`/`BRIDGE` → `render/hands.yaml`、`render/`;projector 的 `TEAM` 上溯层级;`dispatch.sh` 派发 `render/<platform>/apply.sh`;`hands.yaml:109,111` cc 脚本路径(若 Wave1 未改);`install-team.sh` 对 hands.yaml/project.sh 的引用;external_bridge 文档指针留 `render/README.md`。
- **验收**:`python3 materialize/render/projector.py --selftest` + `materialize/render/plugins.py --selftest` + 端到端 install-team 冒烟。
- **commit**:`refactor(team): wave7 bridge 物化后端并入 materialize/render`。

### Wave 8 — README + 文档收尾
- 重写 `team/README.md`(现严重漂移)+ 写 team-layout §0 组织铁律;`core/README.md` 补铁律。
- 同步 §1.F 的 10 篇 docs/design 引用(`team/scripts`→新路径);`check_doc_drift.py` 跑绿。
- **team-ops / eval 不改名**(保留身份)。
- **commit**:`docs(team): wave8 README 重写 + 路径引用同步`。

### Wave 9 — 验收
regen `.gen`(gen-team.sh)无漂移;全 CI 套件绿;live 冒烟:容器内 `install-team.sh` + brain-mcp 重连(`team_tools` 经新 `materialize/resolve` 读 roster)。

---

## 4. 全局验收清单(套现有 CI `team-roster-validate.yml` + `brain-mcp-selftest.yml`)

```bash
# materialize 流水线(路径随波次更新)
python3 team/materialize/resolve/roster_resolver.py --selftest
python3 team/materialize/assemble/manifest.py        --selftest
python3 team/materialize/render/projector.py         --selftest
python3 team/materialize/render/plugins.py           --selftest   # 原 materialize.py
python3 team/materialize/check/validate_roster.py    --regen
python3 team/materialize/check/check_doc_drift.py
bash    team/materialize/views/gen-team.sh                        # regen .gen 无漂移
# team-ops ingest
python3 team/team-ops/pipeline/ingest/reverse-import.py --selftest
# brain-mcp 不回归(共享库经新路径)
python3 brain-mcp/routing.py && python3 brain-mcp/selftest.py
python3 brain-mcp/selftest_projector.py && python3 brain-mcp/selftest_reflux.py
```

**判绿铁律**:每波结束跑上表对应子集;Wave 6d / Wave 7 跑全表 + live install-team 冒烟。任何一条红 → 不进下一波,`git revert` 该波。

---

## 5. 不变式(执行期红线)
- **core/ 不动**:roster/roles/resources/skills 路径稳定;brain-mcp 读 `core/roster.yaml` 全程不受影响。
- **共享库经 shim 迁**:roster_resolver/oc_paths/manifest 三步走,brain-mcp 任何时刻可工作。
- **每波独立可回滚**:一波一 commit;CI 不绿不进。
- **team-ops/eval 不改名**:仅 team-ops 加 `pipeline/ingest/` 一站。
- **外部运行时手动同步**:hermes-home cron `--script` 路径(Wave 3)、`OC_TEAM_DIR`(无需改)——repo 外,列入 live 部署 checklist。

---

## 关联
- [`team-layout.md`](team-layout.md)(目标态设计 + 高层波次 + 完整文件映射附录)· [`team-paradigm.md`](team-paradigm.md)· [`resource-model.md`](resource-model.md)。
- 基线 master `f1d8a41`;引用扫描见 §1(执行前若 master 前进,重扫核增量)。
