# Infra 声明 Contexture 化：会话交接

日期：2026-08-24

## 当前提交点

- 分支：`master`
- 起点：`d60cd6cf docs(handoff): hand over the Team declaration refactor`
- 终点：`9f7648ed docs(infra): recalibrate the chapter, and clear the migration shells`
- 8 个提交

设计与计划：[`docs/briefs/infra-contexture-migration-spec-and-plan.md`](../../briefs/infra-contexture-migration-spec-and-plan.md)

## 这次做完了什么

`infra/` 这个目录名下装着的两个东西被拆开了：

```
oc_app/domains/infra/     声明 · 模型 · 读取 · 校验 · 投影   ← 领域事实
infra/                    build · compose · deploy · probe   ← 交付与运维执行
```

判据不是"文件现在在哪"，是"谁拥有这项事实"。`doctor.py` 留在 `infra/`，因为它从**宿主
crontab** 跑、做 `docker ps` 和 `crontab -l` —— 「系统应该长什么样」是声明，
「它现在实际什么样」是一次探测。

Infra 是最后一个声明数据还在 `oc_app` 之外的域。现在没有了。

## 起点上的四条实证（不是判断）

| | 症状 | 根因 |
|---|---|---|
| 1 | oc_app 的 infra 域**整个是坏的**：`edges()`/`findings()`/`procedure_diff()` 全抛 | Team 重构删了 catalog，`api.py` 改对了、fork 没跟 |
| 2 | CI 是**空触发**：paths 写了 `oc_app/domains/infra/**`，没有一条命令碰它 | 所以第 1 条在 CI 里是绿的 |
| 3 | `selftest_procedures` **11 过 4 败**、`selftest_edges` 直接 AttributeError | `onboard-http-mcp` 还在问已退役的 catalog 要 `transport` |
| 4 | 两条 `declared_in` 悬空 | Team 根壳删除的遗留；`graph_findings()` 能抓，但没接进 CI |

## 三个判断（不是搬运）

### 1. 能力的真相源：Team catalog → 网关路由表

Team 不再声明 `transport`。真相源换成 `external/gateway/agentgateway/config.yaml` 的
**target 表** —— 在表里就是"它有常驻端点"，因为那是**真的在路由**，不是自述。

第一次跑就抓到一个真缺口：**`github-mcp` 有 4 条路由，全仓没有任何 compose 服务或组件
声明这个主机**。那四份 GitHub 精确授权是 Team 重构里第一次被启用的（在那之前走 stdio，
生成器只服务 http 叶子），所以这个洞是那一刻才暴露的。已登记，未猜。

`lark` 从 exemplars 里拿掉了：它的网关路由随 `info-interaction-officer` 的工具包装一起撤了，
lark-mcp 容器还在跑但没人够得到 —— 它不再是一条走完的路径。

### 2. `known_gaps.yaml`：让"暂不处理"变成被声明的选择

`graph_findings()` 接进 CI 之后立刻有个问题：有些缺口的处置是**产品判断**，
校验器替不了人拍板。不解决就只有两个选项 —— 永远红的闸，或者没有闸。

所以有了这张表。未登记的缺口红；登记过的绿，但**有名有姓、有理由、有 owner**。
两个方向都守：出现没登记的红，登记了却不再出现**也红**（棘轮，防止它只进不出）。

这是 ADR 0104 对 infra 无写契约那一手的同一个动作。

### 3. `Hand` 撞词：登记，不改

Team 的 `Hand` 是运行时**类型**（3 个），Infra 的 `Hand` 是**席位**（5 个）。
`hand://` 有 **159 处**引用，横跨 activity / workitem / distribution / cockpit / runner / ADR 0096。
改 scheme 是独立一轮的事，塞进搬迁里会让搬迁不可回滚。已在两边声明处各写一段交叉引用。

## 最险的一步怎么保的

S5 合并两份实现（`api.py` 661 行 + fork 131 行 → 一份）。**不是靠 review，是靠差分**：
一次性脚本比对两份实现在 raw / validation_errors / model / machines / hands / components /
refs / resolve / resources / expectations / expectations_by_target / procedures /
procedure_diff（每个 exemplar + 未知 subject）/ gateway_capabilities / edges / findings /
known_gaps / unregistered_findings 以及全部纯函数上的输出，**抛出的异常也比**
（一样地失败也是行为一致）。活数据 + 一份专门构造的合成声明（多路径 declared_in、
悬空 depends_on、指向不存在对象的断言、自指备份探针、重复网关 target、未知 produces kind）。

**81 项比对，0 不一致。** 脚本没有入库。

差分抓到唯一一处差异：`resolve()` 对畸形 ref 的检查顺序。**保留了旧行为**，
虽然新的更省 —— 合并提交里夹带行为改动会让合并没法 review。

搬迁还**捡回三道 fork 从来没有的闸**（surface 归属唯一性、depends_on 引用完整性、
整个 Hermes Agent Provider 契约）—— 如果当初只是"删掉老的留下新的"，这三道会静默消失。

## 一条纪律（改代码前先读这条）

**`oc_app/domains/infra/__init__.py` 是惰性的**，和 `oc_app/__init__.py` 一样，理由也一样。

这不是洁癖，是运维约束：`doctor.py` 从宿主 crontab 跑，在容器外。
急切的 `from .controllers.role import InfraRole` 会把整个 Contexture 框架
塞进一个 cron 任务和一份 YAML 之间。

**两个条件都验过**：没有 contexture 时整套 selftest 跑得通；有 contexture 时 `InfraRole` 正常解析。

## 怎么验证

```bash
# 声明模型(不需要 jsonschema)
python3 oc_app/domains/infra/assets/infra-ops/selftest_edges.py          # 25/0
python3 oc_app/domains/infra/assets/infra-ops/selftest_expectations.py   # 15/0
python3 oc_app/domains/infra/assets/infra-ops/selftest_procedures.py     # 12/0 ← 必须 0 败

# 需要 jsonschema
python3 oc_app/domains/infra/assets/infra-ops/validate.py
python3 oc_app/domains/infra/assets/views/gen_system_view.py --check
python3 infra/governance/doctor.py --selftest

# 需要 contexture
python3 oc_app/tests/check_infra_domain.py
python3 oc_app/tests/check_architecture_infra_differential.py
```

CI：`infra-validate.yml` 跑前六条，`oc-app-selftest.yml` 跑后两条。

⚠️ **实施机器没有 pip，装不了 `jsonschema`，也装不了 `mcp`。** 中间三条是靠一个只覆盖
本仓 schema 实际用到的关键字的 Draft 2020-12 子集校验器跑的（写在 scratchpad，未入库，
自校验过：故意破坏声明它确实会红）。`check_infra_domain.py` 本机**没跑过** —— 只有 CI 跑得了。

---

## ⚠️ 待办

### 1. 登记在 `known_gaps.yaml` 里的三条

| 缺口 | 要谁定 |
|---|---|
| `github-mcp` 无人承载 | 漏了 compose 服务，还是它跑在别处、该给一条 remote-node 声明？**查清之前不许猜** |
| `hermes-native-cron` critical 无断言 | 「白名单 snapshot 里那几个 job 还在 s6 手里跑着」怎么测？现有七种探针答不了 |
| `memory-space` critical 无断言 | Memory 坏的形态是「内容不对」不是「进程没了」，同上 |

删掉登记项要连着修好缺口 —— 棘轮会抓「登记了却不再出现」。

### 2. `infra://model-provider-quota`

`declared_in` 没有、`recovery: TODO(创始人补充)`、`doctor: declared`。
一条什么都不声明、什么都不检、恢复步骤是待办的记录，不满足 `components.yaml` 自己写的
入选判据。**补实还是删掉，是创始人的决定**，本轮没动。

### 3. `Hand` 撞词

改 infra 侧为 `Seat`，还是改 Team 侧为 `Runtime`？159 处引用，独立一轮。

### 4. `infra_view.py` 的去留

它现在**没有任何程序消费者**（老的 `dumper/adapters/infra.py` 随迁移消失，cockpit 后端
不读 `infra/.state/health.json`），只剩 CLI 人读。本轮跟 doctor 走了，下一轮该判是留是删。

### 5. `learning_heartbeat.sh` 的归属

它看的是备份、reflux、reflect 账本 —— 那是 7-selfcheck，不是 infra。但它有活的宿主
crontab 注册，且 ADR 0056 明确它**刻意在 OC 调度体系之外**（看门狗不能和被看的狗共用调度器）。
本轮不动。

### 6. `backup-age` 对仓内路径是弱的

`_backup_timestamp()` 的兼容模式跑 `git -C <path> log -1`。对**独立备份仓**（如 storage 的
`backup_git`）这是对的；对**仓内子目录**它返回的是本仓 HEAD 时间，跟子目录改没改无关。
`notebook` 这条现在就是这种情况（vault 已进主仓）。本轮只把它指对了地方，没改探针语义。

---

## 不是这次弄坏的（起点上就红着）

跑回归时会看到这三条，都来自 `6a79b3c6 refactor(team)!`，在本轮基线之前：

- `architecture/assets/architecture-ops/validate_model.py` —— `citizen.team` 的 source_ref
  指向已删除的 `oc_app/domains/team/controllers/__init__.py`
- `tools/verification/check_domain_layout.py` —— `team missing infrastructure/`
- `gen_system_model.py --check` —— `system-model.v1.json` 漂了

第三条**验证过与本轮无关**：在基线 worktree 上重跑生成器，产出与本轮重跑的产出**逐字节相同**，
所以本轮对语义卡和设计章的编辑没有改变那张图。没有顺手重生成 —— 那会让一个因 Team 遗留而
红的闸看起来绿了，而 `citizen.team` 那条断链并不会因此修好。

`tools/migration/check_oc_app_layers.py` 的四条失败同理（account / conversation /
schedule / work_execution），**infra 是 0 条**。

## 相关文档

- 设计与计划：`docs/briefs/infra-contexture-migration-spec-and-plan.md`
- 现状章节：`docs/design/6-infra/infra.md`（本轮已校准，每个代码锚点都存在）
- 目录说明：`infra/README.md` · `oc_app/domains/infra/assets/README.md`
