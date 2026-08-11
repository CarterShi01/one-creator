# OC 开放事项台账(TODO)

> 项目级"挂着的事"单一清单 —— 已定但没做完 / 等某条件 / 等创始人拍板的开放项。
> 规矩:一项一行块,写清 **状态 · 归属 · 堵点 · 下一步 · 引用**;做完就删(不留已完成噪音,历史在 git)。
> 详情各归其位(ADR / runbook / design),这里只放指针 + 当前卡在哪。**不写真 IP/凭证**(见 [[dont-commit-ips-acl-to-git]])。

最近更新:2026-08-08

---

## ★ 推进次序(总纲 —— 先读这条,再读下面任何一项)

创始人定 2026-08-03。**下面每一项「什么时候轮到它」由这三阶段裁决,不由条目自己的紧迫感裁决。**
一项技术上无堵点、且很想做,不等于现在该做 —— 先看它落在哪一阶段。

**阶段 1 · 跑通 + 用起来(← 当前所在)**
把现有流程端到端跑一遍、连续用一段时间,确认基础功能没问题。
只做:让主路能跑通、修挡路的 bug、补**会静默失效**的可观测(静默失效在使用期里等于没在用)。
不做:成本/用量统计、新自动化能力、任何优化。

**阶段 2 · 把自动化流程搭起来**
auto-company、graph engineer、loop engineer 那一类。
⚠️ 后两个**仓内零落点**(全仓 grep `graph.engineer` / `loop.engineer` 无命中)—— 它们目前只是名字。
进本阶段前先各自定义:是什么、边界在哪、与现有 Workflow/WorkItem 什么关系。
auto-company 那批提案已有出处(见「目标层/组合层治理」节的挂起下游)。

**阶段 3 · 拿用量成本去优化自动化流程**
到这一步才建用量探头,用真实成本反过来削自动化流程里贵而不值的环节。

### 这条次序自己的代价与欠账(记下来,别到时候重新推一遍)

- **已知接受的代价:token 是时间序列,不采就没有、补不回来。** 阶段 3 之前不建探头 =
  阶段 1、2 期间的真实成本分布**永久缺失**,阶段 3 起才开始攒,且要再等一段才够判断。
  **这是明知的选择,不是遗漏** —— 将来别把它当"当时漏了"重新捡起来吵。
- **阶段 3 的探头有两个消费者,别只照一个设计**:① 目标层的 S4 注意力份额要的是
  **per-project**(我说 50% 创业,实际烧在哪);② 本阶段自己要的是 **per-step / per-workflow**
  (自动化流程哪一环贵而不值)。两者维度不同,设计时一并考虑,别建完 ① 再返工。
- **阶段 2 与「注意力配额错配」那条直接相撞,未裁决**:那条把 auto-company 提案批挂起,
  理由是「全部作用在 amplifier 域,裁决前推进等于给配额为 0 的域加料」;而本次序的阶段 2
  正是要推进它们。**实质等于选了该条的 A 案**(承认当前就是要建工具),但 `budget` 只有创始人能手改。
  → 待创始人在阶段 2 开工前明确:改 amplifier budget 到真实值,还是知情地在 0 配额域上推进。
- **S4 当前那个份额是估算,且它的自检是死的**:`cards-only` 分支下 `tokens={}`,
  使 `S3-attribution-poor`(专门喊"归属不可信"的告警)恒不触发 —— 即**归属最差的档位里,
  查归属的告警关着**。屏上 `basis_note` 会说明是卡动估算;别把那个百分比当 token 份额读。
  引用:`project/project-ops/sensors.py:281-345` · `project/project-ops/thresholds.yaml`(0.7/0.3)。

---

## runlog 写侧导出与备份接线

- **状态**:⏸ 暂不做 · **归属**:context/memory · **决定**:2026-08-08 本轮先不施工,只留 TODO
- **堵点/why**:Context layers M6 #2 已登记 `runlog` carrier 为 `planned`,读侧 `runlog://` 可用,
  但写侧 `runlog-export` 尚未设计。未决三点:① 导出格式(每 run 一个 md / 按天聚合 / JSONL);
  ② 触发时机(run 结束即导 / 收工批量 / cron);③ 备份接到 `oc-brain-bus` 哪条线。
- **下一步**:先定上述三项设计;再建 runlog-export;确认能写出真内容后,把 `memory/domain.yaml`
  里的 `runlog.status` 从 `planned` 改为 `implemented`,并同步更新 registry parity 相关兼容视图。
- **引用**:`docs/handoff/2026-08-08-context-layers/002-dev-brief.md` · `memory/domain.yaml`

## ~~关单不归档 unit 目录~~ ✅ **已实现(2026-08-11)**

- ADR 0110 ① 的「关单退役 = 整个目录 archive」此前只是设计意图,实现里没有 ——
  关单后 unit 目录仍在原处,`known_boards()` 照样扫得到,**新后端继承了它本该治好的伤**。
- **已兑现**:`memory_space.archive_unit()` 把单元整体移进 `<project>/_archive/`
  (下划线开头 → `is_unit` 认不出 → `units()` 天然不列)。终态由 workitem 公民的
  新端口 `retire_context` 触发(accept / cancel 两处),接线在 `app/wiring.py`。
- **两条一起成立才算对**:板真的消失 **且** `work://` ref 仍解析得到 ——
  `unit_dir()` 活的优先、归档的兜底(ADR 0096「ref 是身份」;少了兜底,
  关一次单就把那件活的历史 ref 全打成死链)。选测 `selftest_unit_retire` 8 条守着。
- 失败处置:归档失败**不回滚关单**(活确实关了),但**不静默** —— 吞成 warning
  经 `retired` 字段端回调用方。
- **连带,已于 2026-08-11 兑现**:`live_boards()` 那层补偿**已删**(ADR 0112)。
  它当时被留下的唯一理由是「`OC_CARD_BACKEND=hermes` 仍是受支持的回滚路径,
  而 Hermes 那边没有删板原语」;Hermes kanban 彻底退役后这个前提没有了,
  三者(补偿层 · `kanban_export` · 11 个钉死后端的选测)按当时说好的**一起退了**。
  ★ 顺带修掉它一处从未被发现的越界:`live_boards(project_boards=[p])` 看起来是
  「按项目取活板」,实际上 `project_boards` 只是被塞进结果集合,函数体接着把**全部**
  active 的 WorkItem 的板无差别加进来 —— **它从来没有按项目过滤过**。
  两个"项目内"的调用方(`recall_api` / `board_resources`)因此一直在扫别的项目的板。
  现改用 `pickup_boards()`(同一份数据上真的按项目收窄的那个)。

## ★ `plan_tools` 仍在 Hermes kanban 上 —— 拆卡这条路是**跨库断的**

- **状态**:开放(功能缺口,**挡着 ADR 0112 的最后一步**)· **发现**:2026-08-11,退 Hermes kanban 时
- **事实**:`brain-mcp/domains/execution/plan_tools.py`(687 行)**整个绕开 `kanban_tools`**,
  直调 Hermes 原生:`kb.decompose_triage_task` / `create_task` / `link_tasks` /
  `recompute_ready` / `get_task`,写的是 Hermes 的 `kanban.db`。
- **后果不是"没迁完",是 `plan_work` 这条路端到端断了**:
  `workitem_service.bind_root` 经 `kanban_tools.create` 把 root 卡建在 **Backlog**,
  而 `plan_for_root` 拿那个 id 去 **Hermes 库**里 `kb.get_task` —— 查不到,
  直接返回 `{"error": "root card not found: …"}`。**拆卡拆不下去。**
  (这条**不是**本次退役造成的:默认后端翻成 backlog 那一刻就断了,ADR 0110 阶段 D。)
- **它挡着什么**:`execution_adapter.py` 与 `hermes_native.kb()` 因此**不能删** ——
  brief §3-4 把这两件列为可删,没有把 `plan_tools` 算进来。ADR 0112 的其余部分已完成。
- **新落点已经现成**:`backlog_backend.create_graph()` 就是为它写的
  ——「Hermes 的 `kb.decompose_triage_task` 是整批原子建图(`plan_tools.py:289` 逐字)」
  是那个函数 docstring 的第一句。它用 Backlog 原生 `drafts/` 做三段式补偿
  (全建 draft → 全建成才批量转正 → 用最终 id 回填依赖),解决了「Backlog 一张张建、
  建到一半崩会留下半张图」这个原子性缺口。
- **下一步**(需要逐条对照,不是照搬):把 `prepare_goal` / `extend_plan` / `plan_for_root` /
  `stage_plan` 四个入口改吃 `create_graph`。要**逐条**核对的语义差别:
  ① `auto_promote`(Hermes 概念,新面 `ready` 是现算的,没有可 promote 的);
  ② `root_assignee` 与「root 是每张子卡的下游」那条边方向(`selftest_extend_plan`
     整个文件就是为钉死这个方向而写的,别改坏);
  ③ `triage` 首拆与 `extend_plan` 追加两条路的分叉判据(root 状态);
  ④ `_apply_profile_landing` 的 assignee 落位。
  迁完之后:`selftest_extend_plan` 跟着迁夹具,`execution_adapter.py` +
  `hermes_native.kb()` 才能删,ADR 0112 才算真的收干净。
- **引用**:`brain-mcp/domains/execution/plan_tools.py` ·
  `brain-mcp/domains/execution/backlog_backend.py::create_graph` ·
  `brain-mcp/usecases/plan_work.py` · `brain-mcp/tests/selftest_extend_plan.py`

## ~~WorkItem 的 `board_ref` 与新后端的板 slug 结构不兼容~~ ✅ **已修复(2026-08-11,ADR 0112 收尾复查)**

- **原状**(供归档理解):WorkItem 公民生成的是**单段** `kanban://wi_<id>`
  (`workitem/manager.py`),而新后端的板必须**两段** `<project>/<unit>`
  (`kanban_backlog_facade._split`,缺一半就抛,「不猜」)。后果:`bind_root` 拿
  `board_ref` 去调 `find_by_created_by` → `_split` ValueError → 落 `binding_state="failed"`,
  **每一件 WorkItem 都绑不上 root 卡**,不崩、不报到人面前。该错早于 ADR 0112
  (ADR 0110 阶段 D 翻默认后端时引入),直到本次收尾复查才被发现
  (见「三个 workflow 选测不在任何闸里」——暴露它的测试从没被跑过)。
- **选了哪个方案**:①「WorkItem 的 board_ref 改成两段」——
  板**就是** WorkItem 自己的 Context 单元(`backlog_dir` 嵌在 `unit_dir` 里,
  ADR 0110 §4-3),所以 `board_ref` 不该独立算,该**直接派生自** `context.root_ref`
  的路径部分(scheme 从 `work://` 换成 `kanban://`,路径逐字相同)。这保证两个 ref
  永远指向同一个单元,不会出现"context 建了、board 没建对"的分叉。
- **改了哪些地方**:
  - `workitem/manager.py::workitem_create` —— `unit = "%s-%s" % (workitem_id,
    _title_slug(title))` 算一次,两个 ref 共用;
  - `workitem/manager.py::_reject_unknown_refs` —— "自己的板"改成从
    `context.root_ref` 派生比对,不再独立拼 `kanban://<id>`;
  - `workitem/model.py` 的 `BOARD_REF`/`CARD_REF` —— **加一档,不是整段替换**:
    新增 `<project>/wi_<id>-<slug>[/card_id]` 分支,**保留**原来的单段/两段legacy 档
    (混合模式是永久的:Hermes 没有跨板搬卡原语,存量 WorkItem 的 root card
    永远留在项目板上);
  - `workitem/core/workitem.schema.json` 的 `kanbanBoardRef`/`kanbanCardRef`、
    `workitem/core/artifact-index.schema.json` 的 `cardRef` —— 同步加档
    (这是**第二份**独立维护的 JSON Schema,model.py 的字段声明改了不会自动带上它);
  - `brain-mcp/domains/execution/kanban_backlog_facade.py` 新增 `ensure_board()` ——
    **补的是另一个真实缺口**:新后端的板不会自动 provision(Hermes 的 `connect()`
    会),`bind_root` 建第一张卡前要显式 `backlog init` 一次;
  - `brain-mcp/domains/work/workitem_service.py::bind_root` —— 建卡前调
    `ensure_board`;
  - `brain-mcp/domains/work/workitem_dispatch.py::_WI_BOARD` —— 判据正则改成两段
    (`<project>/wi_<id>...`),**这条本身是一处独立被找到的可见性回归**:旧正则
    单段永远不匹配新后端的两段板名,导致 WorkItem 执行板整体落进"项目板未声明
    members → 可见"分支——一活一板本该 fail-closed 的可见性,被静默降级成对任何人可见。
- **验证**:全库 79 个选测(`brain-mcp/tests/` + `workitem/workitem-ops/selftest_manager.py`)
  红 0;`selftest_workflow.py` 的 root-半边现在能在真实新后端上端到端建卡成功。
- **连带修复的测试夹具**:`selftest_ledger` / `selftest_workitem_root` /
  `selftest_workitem_api` / `selftest_workitem_service` / `selftest_workitem_store` /
  `selftest_recall_scope` / `selftest_work_dispatch` /
  `workitem/workitem-ops/selftest_manager.py` —— 全部用的是旧单段 board_ref 夹具,
  按新形状改写(`selftest_recall_scope`/`selftest_work_dispatch` 的可见性夹具改写后
  **第一次真正测到**上面那条 `_WI_BOARD` 回归,此前一直因为夹具本身是单段而测不出来)。

## ★ workflow 选测不在任何闸里 —— 两个红了没人知道(2026-08-11 收尾复查已处理三个)

- **状态**:主体已处理,**runner 收编本身仍开放** · **发现**:2026-08-11 复查时
- **事实**:`brain-mcp/run-selftests.sh` 只 glob `brain-mcp/tests/`,`workflows/scripts/
  selftest_*.py` 三个**不在任何 runner / CI 清单里**,其中两个在基线 `729a2cb8` 上
  就已经是红的(worktree 复跑确认),没有任何闸会喊。
- ⚠️ `workitem_service.py:347` 的注释里其实已经写过一次
  「2026-08-11 实测炸过一次,而那个选测不在 run-selftests 的清单里」—— **发现过、没修**。
- **已处理**(同一次收尾复查里顺手做的,不是留给下一轮):
  · `selftest_workflow_graph.py` **删除** —— 整个文件是拿一个手搓的 Hermes SQLite
    假件单测 `kanban_tools.instantiate_template_graph`(已退役),与
    `selftest_hermes_contract`/`selftest_kanban_batch`/`selftest_kanban_export`
    是同一类「测 Hermes 本身,被测对象没了」,当时清点选测漏了这一个(它在
    `workflows/` 下,不在 `brain-mcp/tests/` 里,数漏的原因与
    `instantiate_template_graph` 本身被数漏的原因一样)。
  · `selftest_workflow.py` **改写** —— 见上面「Workflow 建图路径断在
    instantiate_template_graph」条,root 半边现在真的测,children 半边测"响亮
    失败在正确的地方"。
  · `selftest_workflow_workitem.py` 本来就是绿的(全用 fake,不碰任何后端),不用动。
- **仍开放**:把这两个仍然存在的 `workflows/scripts/selftest_*.py` 纳入某个 CI/runner
  清单(它们目前都是绿的,纳入不会带来新红,纯粹是"没人在看"这条本身的缺口)。

## Workflow 建图路径断在 `instantiate_template_graph`(ADR 0112 的连带)

- **状态**:开放 · **发现**:2026-08-11 · **2026-08-11 复查更新**:上面那条 board_ref
  结构不兼容已经修好,`instantiate()` 的 **root 半边现在真的能建卡**;children 半边
  (workflow 模板图)仍然没有落点,而且这条独立的缺口比最初判的更具体了。
- `workflows/scripts/workflow.py` 的 `instantiate` 默认 `graph_writer =
  kanban_tools.instantiate_template_graph`,而那个函数已随 Hermes kanban 退役
  —— brief 附录 B.4 判它「0 调用点 · 死代码」,**又一次数漏**:调用点在 `workflows/` 下,
  而计数是在 `brain-mcp/` 里 grep 的。
- **已做**:把默认值那一处从「留下 `AttributeError`」改成**响亮 `RuntimeError`**,
  错误文案直接指出是迁移缺口并给出本条 TODO 的落点。`graph_writer=` 仍可显式注入。
- **没做,且不是简单迁到 `backlog_backend.create_graph` 就完**:那个函数只会建一批
  **平行**的子卡(无父子拓扑之外的元数据),而 workflow 模板图需要的两件事在
  Backlog 卡模型里**都没有落点**,是设计缺口不是实现缺口:
  ① workflow 的 v2 列(`workflow_template_id` / `current_step_key`)——
     Hermes 原生列,Backlog 卡的 `STABLE_FIELDS` 里没有对应字段;
  ② HITL **sticky-block** 手闸(`kb._has_sticky_block`)——
     父卡 done 后人工 gate 仍要保持 blocked、不被 `recompute_ready` 自动放行,
     这条状态机新后端完全没有(`ready` 是纯依赖现算,没有"父 done 但故意不放行"
     这个中间态的容身之处)。
  两者都要先决定"存在卡的哪个字段/哪条边上",才谈得上迁函数。
- **引用**:`workflows/scripts/workflow.py` · `workflows/mcp/server.py:105`
  (`instantiate` 经 MCP 暴露,是活路径不是脚本)· `workflows/scripts/selftest_workflow.py`
  (§②③ 已改成断言"响亮失败在正确的地方",不再假装 DAG/HITL 机制还在跑)

## 项目 slug 与单元板 slug 粒度错配 —— roots 自动识别的项目会被存在性护栏挡掉

- **状态**:开放(设计裁决)· **发现**:2026-08-11,迁 `selftest_project` Section B 时
- **事实**:新后端的板是 **`<project>/<unit>` 两段**;而 `project_scope.resolve()` 从
  MCP roots(CC 的启动目录)派生出来的是**项目粒度的单段 slug**(如 `one-creator`)。
  `app/wiring.py` 把 `kanban_tools.board_known` 接成存在性端口,它对单段 slug 会在
  `_split()` 处直接判 `False`(**不是 `None`**)—— 而 `resolve()` 对 `False` 是**拒绝**、
  对 `None` 才放行。于是**所有 roots 自动识别的项目都会被护栏挡掉**,
  报「自动识别到项目 X,但看板里没有这个 board」。
- ⚠️ 显式传 `project=` 不受影响(用户断言意图那条路直接放行),所以这条**不会全线阻断**,
  只是让"零配置自动识别"这条便利路径失效 —— 而它失效的方式是**报错**,不是静默,
  这一点是好的。
- **下一步**(需要裁决):`board_known` 对**项目粒度** slug 应该答什么?
  三个方向:① 项目存在即 True(存在性从"板"降到"项目");
  ② 端口拆两个(`project_known` / `board_known`);③ `resolve()` 不再做板存在性检查
  (它本来就是**项目**作用域解析,检查板是越权)。**别自己挑一个就实现。**
- **引用**:`brain-mcp/domains/project/project_scope.py::_board_exists` ·
  `brain-mcp/domains/execution/kanban_backlog_facade.py::board_known` ·
  `brain-mcp/app/wiring.py` · `brain-mcp/tests/selftest_project.py` Section B

## `work_changes` 在新后端下会抛 —— 它调的 `comments_since` 是明确不实现的

- **状态**:开放(功能缺口)· **发现**:2026-08-11,退 Hermes kanban 时(顺带查到)
- **事实**:`app/work_api.py` 的变更流(`work_changes`)调 `K.comments_since(...)`,
  而 `kanban_backlog_facade.comments_since` **刻意抛 `NotImplementedError`** ——
  它按 wall-clock 游标读全板评论,是外环 reconcile 的消费游标,属 run 语义(归 `oc.db`
  的 OUTBOX),放进卡语义后端会造出第二套事件源。这个判断是对的,但**调用方没跟着改**。
- 同一函数里 `_CHANGE_EVENT_KINDS` 还含 `completed`/`failed`/`claimed` 三个
  **OUTBOX 闭集里根本没有**的 kind(`run_outbox.OUTBOX_KINDS = {status, done, fail,
  blocked, discovery}`)—— 就算 `comments_since` 修好,这三类也永远筛不出来。
- **下一步**:变更流的"评论"那一半改读 OUTBOX(卡上的话已被四条边取代,自由文本流不再存在),
  kinds 对齐闭集。⚠️ 这要定「`work_changes` 现在到底该报哪些变更」,是设计裁决,不是改错字。
- **引用**:`brain-mcp/app/work_api.py:397` · `kanban_backlog_facade.comments_since`

## `decision_queue` 的 `severity` 没有输入轴了(卡级 priority 退役的连带)

- **状态**:开放(设计裁决)· **发现**:2026-08-11,退卡级 priority 时(ADR 0112)
- `egress.decision_queue()` 给每条「等你 YES」派生一个 `severity`,座舱按它**排序 + 上色**
  (`contract/snapshot.ts::DecisionItem` 必填,`web/src/attention.ts::bySeverityDesc`)。
  它此前唯一的输入是**卡级 priority**,而那个字段已整个退役。
- **当前处置**:恒给 `medium`,并在 `egress.py` 里写清为什么。
  不删字段(破契约)、不编分档(让人按不存在的判据做决定)。
- ⚠️ **这不是退化**:卡级 priority 在新后端里本来就极少被写(唯一写口 `kanban_priority`
  写的是 Backlog 的三档),`_sev` 拿到的几乎总是 `None`,一直在走 `medium` 兜底。
  变的只是"从偶然恒 medium"变成"明确恒 medium"。
- **下一步**(需要裁决):接上**真正那根轴** —— WorkItem 标签上的
  `workItemPriority(labels) = impact*4 + urgency`(`cockpit/web/src/work-item-labels.ts`)。
  路径是通的(卡 → board → WorkItem → labels),但 `egress` 在边界层、拿 WorkItem 要经端口,
  且要定"卡的 severity 是否就等于它所属活的优先级"。**不在本轮自行发明。**
- **引用**:`brain-mcp/kernel/boundary/egress.py::_DEFAULT_SEVERITY`

## run 回执断供 —— `run_outcomes.sync()` 已无触发点,且它的词汇表也对不上新事件流

- **状态**:开放(功能缺口)· **发现**:2026-08-11,退 housekeeping 时(ADR 0112)
- **堵点**:这条**不是**退 housekeeping 造成的,是它照出来的 —— 退役前就已经全量空转:
  1. **没有触发点了。** `run_outcomes.sync()` 的唯一生产调用点是 `housekeeping.sweep()`
     (5 分钟 cron)。brief §2 只清点了 sweep 的 reclaim / promote 两件,**漏了第三件**
     (closed run → metadata-only Records)。而那两件在新执行面上都有更好的接班人
     (租约 TTL / DAG 现算),**第三件没有**。
  2. **就算有触发点也编不出记录。** `run_outcomes._OUTCOME` 的键是 Hermes 的 attempt 词汇
     (`completed`/`reclaimed`/`crashed`/`timed_out`/…),而新的 `run_outbox.closed_runs()`
     从 OUTBOX 终态事件派生,`outcome` 只有 **`done` / `fail`** 两个值 —— 一个都对不上,
     `compile_run()` 对每一行都返 `None`,全部计入 `skipped`。
  3. **时间戳格式也对不上。** `_iso_utc()` 收 epoch 整数,`run_outbox` 写的是 ISO 串
     (`_now()` = `"%Y-%m-%dT%H:%M:%SZ"`),`int()` 抛 → 返 None → 同样跳过。
     换句话说 ①②③ 任意一条单独成立,回执就是 0 —— 三条同时成立。
- **另注**:那条 cron 在被删之前 `last_status` 一直是 `error`,指向 restructure 前的旧路径
  `brain-mcp/bridge/housekeeping/housekeeping_tick.py`,自目录重排起就没跑成过一次。
  所以"退它"在事实上没有减少任何在跑的东西。
- **下一步**(需要设计裁决,别自己发明):① run 回执还要不要?要的话 ② 词汇表按
  `done`/`fail` 重写 + `_iso_utc` 认 ISO 串;③ 触发点挂哪 —— 挂在 `complete`/`block`
  的写路径上(事件即回执,无需 sweep)比再起一个周期扫描更合新架构的形状。
- **引用**:`brain-mcp/app/run_outcomes.py` · `brain-mcp/domains/work/run_outbox.py::closed_runs`
  · `brain-mcp/tests/selftest_run_outcomes.py`(仍绿 —— 它喂的是 Hermes 词汇的假数据,
  正是这类闸测不出真实断供的原因)

## ~~kanban_export 暂留~~ ✅ **已删除(2026-08-11,ADR 0112)**

- 它备份的是 Hermes 的 `kanban.db`,留着的唯一理由是「`OC_CARD_BACKEND=hermes` 仍是
  受支持的回滚路径」。Hermes kanban 彻底退役后这个理由消失,它与那些钉死后端的选测一起退了。
- **备份缺口留档**(它解释了当年为什么不能简单地"卡是 markdown 所以不用备份了"):
  卡确实是 markdown,但落在 `<HERMES_HOME>/memory`,而那个目录当时**不在备份白名单里**
  (白名单有 `memories/` 复数,没有 `memory/` 单数)—— 缺口不是消失了,是**换了个地方**。
  已修(`hermes-home/.gitignore` 加 `!/memory/`,2h 备份 cron 自动生效)。

## ~~bridge.py 常驻进程堆积(每张派发卡一个,永不退出)~~ ✅ **已消除(2026-08-11)**

- **怎么消的**:不是修了那个泄漏,是**整个 `bridge.py` 删除了**(ADR 0110/0111)。
  外部手从"dispatcher 起占位进程代持 run"改成"`/work` 领租约",
  中间那个 `while True` 阻塞进程不再存在,所以"每张派发卡一个常驻进程"这件事没有了。
- **原症状留档**(它解释了为什么这类设计会泄漏):`oc-hermes-agent` 重建后 1.4 小时堆到 36 个
  进程、最老的等于容器启动时间、约 25 个/小时。根因是 `max_wait_seconds=None`(无超时)+
  **设计上就是每张卡一个常驻阻塞进程**等它进终态 —— 卡不进终态就没人收尸。
- **新模型为什么不会重犯**:没有代持进程。"谁在飞"是 `oc.db` 里一条**带 TTL 的租约**,
  过期自动淘汰(`split_and_acquire` 每次调用先 `DELETE ... WHERE expires_at < now`)。
  一只挂死的手不再占住任何进程,只占一条会自己过期的行。

## hermes-home 的 GitHub PAT 明文落盘

- **状态**:未处理 · **归属**:创始人(涉及凭证轮换)· **发现**:2026-08-06
- **事实**:`hermes-home/.git/config` 的 remote URL 里存着
  `https://x-access-token:<PAT>@github.com/CarterShi01/oc-brain-bus.git` —— **明文**。
- **为什么是问题**:profile 是**状态隔离,不是文件系统沙箱**(CLAUDE.md 明写),
  任何一只手都读得到那个文件。而这把 PAT 能写 `oc-brain-bus` ——
  那里装着 `memories/`(USER.md 用户画像、MEMORY.md 跨项目约定)与全部 WorkItem manifest。
- **缓解现状**:`.git/` 本身不被跟踪,所以**不会**被备份出去;`hermes-home/.gitignore` 顶部
  也明写「推送凭证放 .git/config 的 remote URL,不进备份」—— 出境面是干净的,
  风险面是**本机任何 agent 可读**。
- **下一步**:换 SSH deploy key 或 git credential helper;按 handoff 那条纪律
  「已泄漏的先轮换再说」,换之前先在 GitHub 撤销现有 PAT。
- 引用:`docs/design/repo-topology.md` §4 · `hermes-home/.gitignore` 顶部注释

---

## ⚠️ kanban 库无备份(已知未缓解的数据丢失风险)

- **状态**:🔒 **已认领 —— 由另一个 session 处理(创始人 2026-08-06 指派)**,别在本条上重复开工
  · **归属**:创始人裁定备份形态 · **发现**:2026-08-06 写 `repo-topology.md` 时量化
- **事实**:`hermes-home/kanban/` = **129 个板库 · 1231 张卡 · 411 条 run · 33 MB**,
  被 `hermes-home/.gitignore` 的 deny-by-default 排除,**没有任何备份**。
  `state.db`(25M)、`sessions/`(2.1M)同样无备份。`.env`/`gh` 不备份是对的(密钥)。
- **为什么是欠账不是取舍**:`brain-home.md` 记的理由是「二进制、不是项目 repo 里的可读线」——
  那只解释了**为什么不进 git**,没解释**为什么可以完全没有备份**。两件事被混成了一件。
- **最要命的不对称**:WorkItem manifest(106 件)**有**备份、执行图**一张都没有**。
  盘挂了能恢复"有哪些活",但 1231 张卡连同正文、评论、DAG 边全丢 ——
  业务层活着、执行层归零,而两边本来靠 `runtime.root_card_ref` 一一对应。
- **下一步**:定备份形态。候选:① sqlite `.backup` 定时导出到 `oc-brain-bus`(二进制进 git,
  33M 会让仓涨);② 导出成 md/jsonl 快照再进 git(可读、可 diff,但要写导出器);
  ③ 盘级快照(不归 OC 管,归 VPS 供应商)。**别默认选 ①** —— 它把二进制塞进一个
  以可读性为价值的备份仓。
- 引用:[`docs/design/repo-topology.md`](design/repo-topology.md) §1.2 · `brain-home.md` §4

---

## 完全自动化的架构机制(⏸ 本轮不做 · 讨论稿已落地待续)

- **不是执行体/hand 分布问题,是架构机制问题。** 讨论一度绕到「哪些角色能自治执行」
  (`hand: hermes` 14 个 vs `claude-code` 23 个)—— 那是**表象**。真问题是
  **整条链路怎么在无人干预下自我推进**:谁触发下一步、失败怎么退、人在哪几个点必须介入。
- **已定的部分**(全在讨论稿里,别重推):拓扑走 **pull**(GitHub Actions runner 模型,非 push);
  `work_next`/`work_signal` **已经是 runner 协议**——「人就是现在的 runner」;
  `ocgo` 若要做是**常驻 CLI,不是第五个 slash 命令**(故不破四命令封顶法);
  「在场自动化」这一档用 CC 自带的 `/loop` + SessionStart hook 就能覆盖,**不需要新件**。
- **一处已更正的判断**:`spawn_fn` 起的是核心机上的 bridge 占位进程,**对手侧零触达** ——
  它不解决「CC/Codex 常驻领活」。别再从那个方向推一遍。
- **未定的部分**:讨论稿 §7 的六个未决问题(分发形态 / 多机并发下 `work_lease` 够不够 /
  沙箱选型 / 升级门表达式住哪 / …)。
- **与「per-project token 探头」那条同性质:是以后要考虑的事,不是今天。** 现在推它,
  等于在使用形态还没稳定时先把机制固化下来。
  状态:⏸ **本轮不做** · 归属:architect + 创始人 · 堵点:使用形态未稳定
  (先把「在场自动化」跑起来攒真实数据)· 下一步:等 `usage-depth` / `unhappy-path`
  两份计划落地并真实用过一段,再回头裁 §7 ·
  引用:[`briefs/full-automation-runner-ocgo-discussion.md`](briefs/full-automation-runner-ocgo-discussion.md)

## `~/.claude/` 里一个 OC 命令/技能/hook 都没物化 —— 盲测 actor 因此大面积假红

- **现象**:核心机 `claude-user` 的 `~/.claude/{commands,agents,skills,hooks}` **四个目录全空**。
  而 `team/core/resources.yaml:832` 里 `/work` 是 `tier: 0`、`hand: '*'`、`project: '*'` 的声明
  —— 也就是"人人都该有"。**声明在,现实没有。**
- **后果**:S 系列盲测 actor 走的是用户可感知入口(斜杠命令),入口不存在 → 大批步骤红。
  最直接的证据是 `s7/S7_PARTNER_WORK` 的 transcript 只有一句:`Unknown command: /work`。
  `e2e/cases` 的 `CC05` 长期 skip("no OC hooks found in ~/.claude")是同一件事的另一面。
  状态:📌 已记 · 归属:core · 下一步:在核心机跑 equip 物化(或确认它本该只在 profile 家里) ·
  引用:`e2e/report/mode-b/all-20260805-093639/s7/steps/S7_PARTNER_WORK.md`

## `team/.gen/` 比声明源落后 5 天(生成物 in-sync 闸没拦住)

- **现象**:`oc-cockpit` 角色 2026-08-03(`fb8f176`)进了 `team/core/roster.yaml`,
  而 `team/.gen/{roles.tsv,roster.v1.json,portal.json}` 最后一次重生成是 2026-07-29(`825cfd2`)。
  跑 e2e 时生成器补上了差额,才让这条漂移显形。
- **为什么值得一条**:这正是验证面 §3 第①档要消灭的形状(同一份真相两处、第二处没跟上),
  而 `team-roster-validate` 那道闸**没拦住**。闸没拦住比漂移本身更值得查。
  状态:📌 已记 · 归属:dev · 下一步:查 `team-roster-validate` 的 in-sync 检查为何放行 ·
  引用:`.github/workflows/team-roster-validate.yml`

## 两条 board-view 守卫在 pristine HEAD 上就红,且不在 CI 里

- **现象**:`cockpit/web/e2e/board-view.spec.ts` 的「看板上的卡可点开」与「后退再前进不会
  凭空弹出上次点的卡」两条,在**未经改动的 HEAD** 上就失败;失败时页面已变成**登录页**。
- **已排除**:「`board` 参数在 `BoardView → ProjectBoards → Shell` 链上丢失」这一假设 ——
  `ProjectBoards` 的 `onOpenCard={(card) => onOpenCard(card, board.board)}` 绑定是对的。
- **为什么值得一条**:它守的正是「四动作闭集从运行页整个够不到」这类回归(用例注释里写明),
  而守卫本身失守且不在 CI —— 真出回归没人会知道。
  状态:📌 已记 · 归属:dev · 下一步:定位为何点开卡后落到登录页(疑与离线 fixture 下
  `fetchBoardCard` 无 OFFLINE 分支有关,待证) · 引用:`cockpit/web/e2e/board-view.spec.ts:104,113`

## 三个 e2e spec 引用已删除的 UI —— partner 套件长期红(c0761b6 的欠账)

- **现象**:`cockpit/web/e2e/` 的 `partner.spec.ts` / `breakpoints.spec.ts` / `ui-actions.spec.ts`
  都在等一个 **`展开 OC 助手`** 按钮,而它在 `c0761b6`(2026-08-03「退役 Panel 本地
  Function Calling —— 净删 3920 行,座舱侧零 LLM 代码」)里**已从 `src/` 删除** ——
  全仓只剩这三个 spec 还在找它。partner 全量 4 条现在 **2 过 2 败**
  (第二条败的是依赖它的截图基线)。
- **为什么值得单开一条**:长期红的套件**等于没有套件** —— 下次真出安全回归,
  没有人会相信它红了意味着什么。这比"少测了一个按钮"严重。
  2026-08-04 加 ADR 0090 的 partner 断言时正是踩到这个:断言并进那条用例后**根本跑不到**,
  只能拆成独立用例才验得了。
- **不要顺手删那段。** 删掉等于把「该测什么」一起删掉 —— 那几行断言的是
  partner 在助手面上的 scope 收窄(只读、无写面、无私域咨询),那条边界仍然存在,
  只是承载它的 UI 换了。**先判「这个能力现在在哪」,再决定是改断言还是补 UI。**
  spec 里已就地留了注释说明来龙去脉。
  状态:📌 已记 · 归属:dev · 堵点:要先确认助手面退役后 partner 的等价入口是什么 ·
  下一步:定位替代 UI → 改三处断言 → 重录截图基线 ·
  引用:`cockpit/web/e2e/{partner,breakpoints,ui-actions}.spec.ts` · commit `c0761b6`

## Hermes 缺一个「看板回收」原语(ADR 0087 修订的欠账)

- **板只增不减**:改成「一个 WorkItem 一块板」后,每个做完/取消的活都永久留下一块 board。
  Hermes 侧**没有任何删除或归档看板的原语**(全仓 `delete_board|archive_board` 零命中),
  `accept()`/`cancel()` 只归档卡。本轮的补偿是**让死板退出所有热路径** ——
  `brain-mcp/native/workitem/workitem_boards.py::live_boards()` 只收 status=active 的活的板,
  四条投影扇出 + 5 分钟 housekeeping cron + 用量账本都改吃它;`known_boards()` 只剩兜底。
  但磁盘上的 board 目录**仍在无界增长**,只是谁都不去碰它了。
  状态:📌 已记·待上游 · 归属:architect · 堵点:原语在 Hermes 侧(vendor 不在本仓,
  且 `create_board` 都还不在 `selftest_hermes_contract` 的契约符号表里)· 下一步:
  给 Hermes 提 `archive_board`/`drop_board`,进契约表后在 `accept()`/`cancel()` 里调;
  在那之前用离线脚本按 WorkItem 终态清 `$HERMES_KANBAN_HOME/wi_*`。

- **投影的板/图上限仍是静默截断**:`adapters/kanban.py` 的 `boards_detail(max_boards=200)` 与
  `graphs(max_graphs=200)` 超限时不吭声。`probe()` 的 meta 只有 ok/error 两档,没有"部分"这一档,
  补它要动快照契约与前端。200 是"够用到该修它的时候",不是"够用"。
  状态:📌 已记 · 归属:dev · 下一步:给 `probe()` 加 partial 档,或在 sources 里补 `truncated`。

---

## 基础数据存储与灾备（未来）

- **基础业务数据从 Git 文件迁到数据库 authority，并定时备份到 `oc-work-bus`**:当前 Goal/Project/
  WorkItem/Team/Infra 等基础业务数据仍有相当部分以 YAML/JSON/Git 文件充当运行真相；未来应先盘点边界，
  再迁为数据库唯一 authority（SQLite/Postgres 按并发、部署与恢复实测选型），不长期双写。代码、协议、
  migration 与设计文档仍留主仓 Git；人读文件至多是数据库生成的 export/seed，不再被运行时反向当真相。
  定时灾备使用数据库原生的一致性 snapshot/logical dump（不得直接复制 live SQLite/WAL），附 schema version、
  manifest、checksum，压缩并在本地加密后推到私有 `oc-work-bus` 的专用 backup 分支/路径；加密密钥留在
  Git 外，访问继续使用 repo-scoped deploy key。bus 在这里**只是一份离线备份介质**，不得恢复为 Cockpit
  在线读写主路、陈数据 fallback 或第二 authority。必须同时定义有界保留策略（日/周/月轮转与体积上限）、
  备份失败告警、定期 restore drill，以及恢复后 schema/行数/checksum/关键查询验收；Git 对大二进制与高频
  备份不合适，设计阶段需用真实数据量验证，超阈值时由对象存储承载 payload、bus 只存加密 manifest/ref。
  状态:✅ **W0-W7 代码已实现并测试完成(2026-08-06)**,**未做生产切换** —— 见
  [ADR 0097](adr/0097-runtime-truth-in-sqlite-storage-and-backup-formats-split.md) ·
  [设计](design/runtime-storage-plane.md) · [执行路径](briefs/runtime-storage-migration-plan.md) ·
  [摸排实测](briefs/storage-and-concurrency-recon-and-plan.md)。
  已落地的:oc_store/oc_export 底座(W0-W1)· WorkItem/records/session/work-lease 四实体换存储
  (W2-W3,公开面零改动)· Card/Run 只读导出补零备份缺口(W4)· 板扇出连接复用(W5,实测
  boards() 5.4x·board_columns() 9.2x 提速)· 备份瘦身(cron/output 移出、_platform 用户表纳入,
  W6.1,已推 `oc-brain-bus`)· 声明层并发写互斥闸(W6.2)· 500 件 CI 性能闸(W7)。
  全程用真实生产数据的只读副本验证(106 件 WorkItem 语义往返全等/字节相同、552 条 records、
  129 块真实 Card 板、subgraph 新旧实现比对全等),brain-mcp selftest 40/40 全绿。
  **未做的**(刻意留白,见下):此分支(`work/team-memory-public-sync`)未合并进容器实际挂载的
  checkout,`migrate_workitems_to_db.py` 未对生产 `hermes-home` 真跑 —— 那是部署动作,
  范围外(已用 `docker inspect` 确认零风险:改动完全不影响当前运行中的容器)。
  · 归属:architect/dev · 下一步:review → 合并 → 对生产 hermes-home 跑一次
  `migrate_workitems_to_db.py`(脚本自带四道验收)→ 部署。

- **上条留下的四个未冻结项**(不阻塞代码实现,上线前必须有答案):
  ① **保留策略**:导出文本随 git 历史无界增长,没有轮转/体积上限;
  ② **备份失败告警**:`backup.sh` push 失败今天只打一行 stdout,ADR 0056 心跳只看 commit 年龄,
     看不见"导出漏了"——`oc_export sweep` 的脏行数应接进心跳(W6 已把 sweep 接进
     backup.sh,但**告警**这一半还没接);
  ③ **restore drill 周期**:ADR 0097 要求上线做一次回滚演练,W2 已做过一次(旧实现读写迁移后的
     导出文件,新旧结果逐件比对零差异),但没定**定期**演练;
  ④ **敏感度分级**:W4 的 Card 导出把卡评论/事件正文**首次**推进 GitHub 私有仓(今天只有
     manifest 在那里)。**当前实现是全量导出,未做裁剪**——需创始人确认卡正文的敏感度是否
     可接受,或在 `kanban_export.py` 里加字段裁剪。
  状态:📌 已记 · 归属:architect/infra-manager · 下一步:④ 在 W4 前定,①②③ 在 W7 前定。

---

## Semantic Catalog 权限模型（待重新调研）

- **重新审视 `private` 卡与 Founder/Partner 双生成物是否属于过度安全化遗留**:当前 Semantic Card 同时有
  `audiences` 与 `exposure(public/scoped/private)`，构建器再按接收者生成 Founder/Partner 两份目录，Partner
  包排除 private 卡并裁掉不可见关系。这个模型安全上保守，但可能把“内容敏感度、对象授权、接收者分辨率、
  运行时 scope”四件事重复表达，带来双 artifact、悬空关系、漂移门和理解成本；尤其静态 Catalog 本身已是
  消毒后的 metadata，而 Memory/runlog/Artifact 正文另有运行时授权读面，早期对安全的过度追求可能仍投影在
  这套概念里。**当前实现先保留，不凭直觉降级安全边界。**
  状态:📌 已记·待调研 · 归属:创始人 + architect · 堵点:真实威胁模型、静态卡敏感度分级与 Partner 产品边界
  尚未重新取证 · 下一步:盘点哪些卡确有不可披露内容 → 区分内容敏感度与对象 scope → 对比“单一 canonical
  Catalog + 每请求 policy 投影”和“构建期双生成物”的泄漏面、复杂度、漂移与 token 成本 → 用对抗测试验证后
  再写 ADR，决定保留、合并或删除 `private`/双生成器概念 ·
  引用:[ADR 0078](adr/0078-cockpit-local-semantic-catalog-runtime-context-and-action-registry.md)、
  [`docs/design/semantic-handbook.md`](design/semantic-handbook.md)。

---

## 目标层 / 组合层治理(ADR 0073-0075)

- **注意力配额与实际投入的错配待裁决(声明 amplifier 0% · 实际近 100%)**:`areas.yaml` 声明
  venture 50 / growth 30 / learning 20 / **amplifier 0**,而 `focus.yaml` 的 `main_thread`
  (「OC Cockpit Phase 1 落地」)与全部 3 条 `week_top` 都在 amplifier;venture 侧最重的目标
  `first-3-users`(horizon 2026-Q4,`why` 写明"外部用户是唯一能证伪这个命题的东西")没有任何
  自动线 —— 唯一通向 venture 的 idea-top3→WorkItem 因上游陈数据(2026-06-15)断至今
  (见本文件「idea-factory 数据通路」节)。workflow 分布同向:7 条里 4 条指向 amplifier,0 条指向
  `first-3-users`。
  ⚠️ **这次偏移在 `areas.yaml` 第 20-21 行被提前预言过**("amplifier 消耗最大而配额为 0,错配度
  会顶格 —— 这恰恰是 ADR 0073 建这一层要捞的那句话"),但捞它的仪器(project-learner 错配度)
  恰是唯一没在真数据上跑过的那台(堵点见下面三条:无 hermes 二进制 / 无 per-project token 源 /
  阈值是拍的)。2026-08-02 由创始人在对话中**手工**捞到 —— 仪器该干的活目前由人代劳。
  **只有两条诚实解法**:(A) 承认当前就是要建工具 —— 手改 amplifier budget 到真实值,并同步处理
  `first-3-users` 的 horizon(改期 / 标 `dropped` / 承认不达成);(B) 维持 budget,把注意力真挪过去
  —— 先判 idea-factory 断线是修还是杀,再把自动化对准 venture 而非 OC 自身。
  **最糟是第三种:budget 写 0、注意力 100%、两边都不动** —— 那目标层退化成装饰,比 `areas.yaml`
  注释担心的"编一个数字"更糟(留一个永不被执行的数字,比编一个还糟)。
  状态:⏸ **创始人裁定 2026-08-02 本轮不做**(OC 本身尚需一段使用调试期,现在改配额等于按未成熟
  状态定基线)· 归属:创始人(`budget`/`status` 任何工具不可写,只能手改 —— Goodhart)·
  堵点:OC 未进入稳定使用期 ·
  下一步:待 OC 进入稳定使用期后在 A/B 间裁决。硬触发点 = `first-3-users` 的 horizon 2026-Q4
  到期强制复盘 —— ⚠️ **该纪律目前无执行者**,本条即是它的人工替身,别指望系统自己提醒 ·
  **一并挂起的下游**:2026-08-02 对照 `github.com/MaxMiksa/Auto-Company` 得出的一批提案
  (给 workflow 接回边使其读自己上一轮产出、把人在环从"闸"改成"舵"、接力棒事务性校验回滚、
  用产物合法性而非退出码判进展)。选 A 则整批有效;选 B 则须先重新对准 venture 再谈。
  ⚠️ 那批提案全部作用在 amplifier 域,**在本条裁决前推进等于给配额为 0 的域加料** ·
  🔺 **2026-08-03 更新 —— 本条被顶部「推进次序」逼到台前**:该次序的**阶段 2 就是要推进这批提案**
  (auto-company / graph engineer / loop engineer),即实质上走了 A 案的路,却没走 A 案的手续
  (手改 amplifier budget + 处理 `first-3-users` 的 horizon)。两份文字现在互相矛盾,必须有一份让步。
  **要么** 在阶段 2 开工前把 budget 改到真实值(= 正式选 A,本条随即关闭);
  **要么** 明确记一句"知情地在 0 配额域上推进,budget 暂不动",让它是一次**有署名的选择**
  而不是漂移。⚠️ 最坏仍是原来那个第三种:两份文字都留着、都不动 ·
  引用:`goal/core/areas.yaml` §20-21 · `goal/core/goals.yaml`(first-3-users)· `goal/core/focus.yaml` ·
  [ADR 0073](adr/0073-goal-layer-fifth-channel-attention-budget-truth-source.md) ·
  [ADR 0076](adr/0076-area-goal-two-horizons-content-domains-gap-cards.md)。

- **project-learner 的"判断质量"验收待补跑**:B1(goal 声明层)· B2(project-ops 机械脊柱)·
  B3(角色 + SOUL + cron 哨兵)已落地,但**本机没有 `hermes` 二进制**,
  凡要真跑 profile 的验收都没做 —— 现在只证明了它**不会乱来**(能力闸:`resolve_resources()=={}`),
  **没证明它说得对**(该合并的合了没、该闭嘴的闭了没、注入挡不挡得住)。
  状态:**已开单，球在核心机** · 归属:创始人（核心机）·
  堵点已消失（部署线 `2026-07-26-oc-cockpit-deploy/013` 已关单）·
  下一步:跑 `python3 tools/verify_goal_layer.py --json out.json` ——
  它把 brief §9.9 里**能被机器判的全部自动化了**（安全矩阵 / 能力闸负例 / 注入 / 静默路径），
  只剩判断质量六条特征与浏览器需人判 ·
  引用:[`docs/handoff/2026-07-27-goal-layer-acceptance/001-dev-brief.md`](handoff/2026-07-27-goal-layer-acceptance/001-dev-brief.md)、
  [`docs/briefs/project-learner-spec-and-plan.md` §9.9](briefs/project-learner-spec-and-plan.md)。
- **S3/S4 拿不到真数字**（B5 已落地，**但真数据未验**）:看板已能按项目切
  （`kanban_tools.board_activity()` 聚合查询 + 快照 `boards` 顶层键），S3 不再永久降级。
  ★ 卡上没有时间戳（只在 `task_events`，且 `events_since` 是 oldest-first+LIMIT 拿不到"最近一次"）
  是当时才发现的，因此新增了聚合查询。
  开发机没有 `kanban.db`，**所以真数据下的读数一次都没看过**。
  状态:已实现·待验收 · 归属:创始人（核心机）·
  下一步:`verify_goal_layer.py` 的 **T1-C**（S3 不再降级 / boards 有 `last_move_at`）·
  引用:[`docs/handoff/2026-07-27-goal-layer-acceptance/001-dev-brief.md`](handoff/2026-07-27-goal-layer-acceptance/001-dev-brief.md)、
  [`docs/briefs/project-instance-attribution-spec-and-plan.md`](briefs/project-instance-attribution-spec-and-plan.md)。
- **阻塞根源:全仓没有 per-project token 成本源**。B5 实施时核实:`team/team-ops/usage/sweep.py` 的两个探头
  (`hermes_usage_scrape` = skill 激活计数 · `gateway_scrape` = 网关 prometheus)与 `otel_ingest`
  (只折叠 skill 事件)**都不是 token、也都没有 project 维度**。
  所以 S4 的注意力份额现在只能跑 `cards-only` 基准(按卡动估算,已在输出里显式标明精度低),
  而不是设计的 `cost+cards`。
  状态:**⏸ 归入阶段 3(见顶部「推进次序」)** —— 技术上无堵点,但按次序不在阶段 1/2 做 ·
  归属:architect ·
  下一步(到阶段 3 再动;以下选层结论 2026-08-03 已取证,别重新调研):
  - **选手侧 OTLP**。网关排除(`external/gateway/agentgateway/config.yaml` 全是 MCP backend,零 LLM 流量,
    最细标签是 role 不是 project);router `cli-proxy-api` 只能覆盖大脑 `think`,**看不见 CC 手**
    —— 手是 `claude -p` 带 OAuth 直连 Anthropic(`team/core/hands.yaml:129-133` 那道 COST GATE 即为此存在),
    而手才是大头。
  - **消费端已建好在空转**:`sensors.py:287-293` 的 `cost+cards` 分支完整存在,
    归属函数 `brain-mcp/registry/project.py:110 slug_from_path()` 也成熟。
    喂进 `cost.by_project`,**`sensors.py` 一行不用改**就活。
  - **动工前先 spike 两个未知量**:装着的 CC 版本 metrics 里有没有 token 字段;
    `OTEL_RESOURCE_ATTRIBUTES` 会不会挂到 metrics 上。当前 `otel_ingest.py:101` 只收 `/v1/logs`,
    且全仓**没有任何地方设过 `OTEL_METRICS_EXPORTER`** —— metrics 管道两头都没接。
  - 之后约六处窄改动:`hands.yaml` 加 metrics 导出 + 注入 project 属性 → `otel_ingest` 加 `/v1/metrics` 分支
    与 token fold → `team/materialize/state/oc_usage.py:72 record()` 加 project/token 字段 →
    投影发 `cost.by_project`/`cost.unattributed` → `brain-mcp/gate/egress.py` 白名单放行
    (construct 式,不列会静默丢)。
  ⚠️ 设计时一并考虑阶段 3 的另一个消费者(per-step / per-workflow),别建完 per-project 再返工 ·
  引用:[`docs/briefs/project-instance-attribution-spec-and-plan.md` §1.3](briefs/project-instance-attribution-spec-and-plan.md)。
- **阈值未经真实数据校准**:`project/project-ops/thresholds.yaml` 的 7 个阈值是**拍的**
  (idle 30/90 · mismatch 15/30 · blocked 14 · 归属 20%)。第一版必然要么太吵要么太哑。
  状态:待观察 · 归属:创始人 · 堵点:B5 已落地,现在缺的是**时间** —— 核心机连续跑 4-6 周 ·
  下一步:按实际噪声率调一次(**改 yaml 不改代码**)。
  ⚠️ 判据要先定,否则"感觉太吵"会变成随手改阈值:
  **高频误报**(标了 high 但你看完什么都不做)→ 调松;**漏报**(你自己发现的问题它没标)→ 调紧 ·
  引用:ADR 0074 §五代价 3。

---

## 记忆横切面(未建 · ADR 0076 概念层已命名)

- **记忆这一层整体未建**。概念层已给它命名并标"待建"
  ([`docs/design/concept-hierarchy.md`](design/concept-hierarchy.md) §2:三域向上溢出成消息、
  向下沉淀成记忆,一出一进两个横切面),但**实现整体延后**(创始人 2026-07-27 定:先写清意图与目标,
  后面再讨论形态)。缺口有三条硬证据:① `BrainSnapshot.learning` 编译到 `CockpitSnapshot` 时被整个丢掉;
  ② `memory` 是意图 target 却不是频道(**能写不能看**,唯一的写读不对称);
  ③ 双向 bus 的 scope 就是 `team + memory`,两者平级但只有 team 有频道。
  状态:待讨论 · 归属:创始人 + architect · 堵点:形态未定(独立 tab vs 横切)+ §3.1 的 cron 可观测前置未做 ·
  下一步:按 brief 讨论定形态 → 先补 cron 进 doctor → 再落 runlog ·
  引用:[`docs/briefs/memory-plane-intent-and-goals.md`](briefs/memory-plane-intent-and-goals.md)。
- **`runlog-export` 未实现,而 CLAUDE.md 曾声称它存在**(`runlogs/` 自动抽取 + 自动 git)。
  2026-07-27 已把纲领改标"待建"并指向 brief —— **纲领里的错误信息比缺失更危险**,
  它会让读的人(和 agent)按"已经在自动归档"来推理。
  状态:已止血(文档已更正),实现待做 · 归属:architect · 引用:同上 brief §4.2。
- **记忆污染少一层缓解**。ADR 0075 §6.2 的三层是 ① 能力闸 ② SOUL 写死 ③ 定期清理;
  原计划的第四层"公网来源天然隔在 runlog 侧"随记忆层一起延后了。
  故在分级建起来之前,`profile_ask` 产生的 profile 记忆**必须**纳入 `records_sweep` 的定期清理,
  且要能按来源(座舱 vs 本地)区分 —— 这条是 ③ 从"锦上添花"升级成必做项。
  状态:待做 · 归属:architect · 堵点:无 · 下一步:`records_sweep` 加座舱来源识别 ·
  引用:[`semantic-handbook.md`](design/semantic-handbook.md) §6.1 ·
  [ADR 0075](adr/0075-cockpit-bot-synchronous-profile-ask-capability-gate.md) §6.2。

---

## records 工作面收尾(ADR 0061)

- **CI 引用完整性检查常驻化**:G4 两次抓到"CI 引用了 install 没拷的文件"(0057 两件 + ops-doc.schema),
  该把"workflow 引用的每个脚本/schema 必须存在"做成 selftest/CI 常驻检查而非一次性回归。
  状态:**部分已做**(ADR 0086)—— `api.validation_errors()` 规则 8 已常驻:注册表声明的每个
  `schema`/`template` 必须出现在 `install-context.sh` 的 cp 清单里(红绿例在
  `validate_carriers.py --selftest`);另加了**自装件不漂门**(`context-validate.yml`)。
  ⚠️ **剩余缺口**:CI workflow 自己引用的脚本(如 `adr-validate.yml` 里的 `gen-*-index.py`)
  仍无存在性检查 —— 规则 8 守的是注册表→install 那条边,不是 workflow→脚本那条。
  归属:architect · 下一步:给 `adr-validate.yml` 模板里引用的每个脚本加一条存在性断言 ·
  引用:`context/api.py::validation_errors` 规则 8 · 狗粮 G4 完成记录(git 历史 docs/work/0061-records-work-plane/)。
- **docs/product/ 根出生**:spec 的 prd_ref 现为 warn 引导;首条 PRD(write-prd)立起后 validator 转硬门。
  状态:待做 · 归属:pm(创始人)· 引用:ADR 0061 后果/idp-standards-layer §3.1。
- **真孤儿检测(卡已关 work 文档还活)**:需联看板状态,gen-work-index/sweep 均只做本地可判定部分。
  状态:待设计 · 归属:architect · 引用:ADR 0061 ⑨/records_sweep.py docstring。
- **substrate 推导的"真相侧"问题**:registry 的 local_workdir 是容器句柄(/workspace/*、/one-creator),
  host 与容器视角都推导不出真相(live 实测:容器把 t2 的 one-creator 看成 t0)。现状:server 只信声明、
  host drift 检查对不可达路径跳过、本轮四项目人工取证写死。终态:推导跑在路径真实的一侧(容器内 ensure
  钩子或双句柄声明 host_workdir/container_workdir)。状态:待设计 · 归属:architect · 引用:reachability.py docstring。
- **存量项目补装 records 承载**:本机 creator-mesh/oc-e2e-demo/agentic-infra 未接入;容器侧项目逐个 install-context(幂等)。
  状态:待创始人拍板批量补装 · 引用:狗粮 G4 完成记录。

## idea-factory 数据通路

### idea-top3-to-cto 每日 cron(注册与否)
- **状态**:⏸ 等创始人拍板(A 先不注册 / B 照常注册 / C 先修北京)
- **归属**:创始人决策
- **堵点/why**:北京 idea-factory 的 top-3 是陈数据(2026-06-15,未再生成)。W4 已按 payload date
  生成稳定 run-id，同一份陈数据重试只复用同一 WorkItem，不会重复建卡；但注册 cron 仍只会反复读到无新价值的数据。
- **下一步**:定 A/B/C;若 A/C,待北京生成恢复后 `hermes cron create ... --script idea-top3-cron.sh`。
- **引用**:`workflows/scripts/idea_top3_to_workitem.py` · `workflows/scripts/idea-top3-cron.sh`

### 北京侧 top-3 生成 cron 恢复
- **状态**:🔴 未做(数据不新的根因)
- **归属**:创始人 / 北京暴露机(CC 够不到)
- **堵点/why**:北京 idea-factory 的当天榜生成 cron 近期没在跑;下游一切(消毒代理/workflow)拉到的都是陈数据。
- **下一步**:登北京暴露机确认/拉起生成 cron。
- **引用**:`docs/design/dify-integration.md` §4a

---

## L3 / 安全分区

### L3 proxy 主机防火墙 egress-only(可选加固)
- **状态**:☐ 未做(非阻塞,纵深加固)
- **归属**:创始人(需 root/网络权限:动网络栈)
- **堵点/why**:主隔离已由 tailnet ACL 提供(`L3→大脑` default-deny);L3 ufw 当前 inactive。加主机层 egress-only(只准出向北京、deny 核心内部)是纵深加固,但错规则会锁死 SSH,需谨慎。真 IP/端口走 gitignored baseline.local。
- **下一步**:按 runbook §3c 在 L3 配 ufw egress 白名单 + 负向验证。
- **引用**:`docs/l3-dmz-proxy-deployment-runbook.md` §3c · `docs/core-zone-firewall-baseline.local.md`(gitignored)

### 私域 Dify 去留
- **状态**:⏸ 等创始人拍板
- **归属**:创始人决策
- **堵点/why**:它当初为"安全中转"引入,但该角色已归瘦 Python 消毒代理(小 TCB 更安全)。私域 Dify 只剩"叶子 LLM 工作流→MCP tool"这一甜区价值(可视化调 prompt / RAG / 分支)。有此类叶子流需求→留并正名为"核心区叶子工具工作室";无→下线(canary 已证接线,flows 在 git,重起成本低)。
- **下一步**:定"近期有没有一条要用可视化/RAG 的单工具流";据此留/下线。
- **引用**:memory「DMZ消毒proxy的安全边界」· `docs/design/dify-integration.md` §4

### notebook / studio 暴露形态按穿透分级复核(ADR 0082)
- **状态**:☐ 未做(判据已立,现存暴露未逐条对齐)
- **归属**:创始人 + architect
- **堵点/why**:ADR 0082 按「写入内容可控性」判档。notebook 的笔记正文**无中介**地被大脑/手直接读取(= 向 agent 注入指令),且 Space Lua = 代码执行 → 当前落**私域不可控面**;studio 是大脑完全控制台,同档。`docs/remote-access.md` 现行程序给的是「应用密码 + IP 白名单/mTLS」的**补偿控制**。需核实 `notebook.enjoyapier.cloud` 当前是否仍启用,再决定:退回 tailnet-only、还是补齐前置(关 Lua / 只读暴露 + `approvals.mode: manual`)后降到可控面。
- **下一步**:①在核心机核 `nginx -T` 实际启用的 site 清单 ②按判据逐面记档 ③不满足即下线站点(保留 conf 可回滚)。
- **引用**:[ADR 0082](adr/0082-reach-tiering-open-controlled-uncontrolled-surfaces.md) · [`docs/design/system-topology.md`](design/system-topology.md) §7 · [`docs/remote-access.md`](remote-access.md)

### Hermes cron 的 job payload 锁成模板闭集(ADR 0082 前置)
- **状态**:☐ 未做
- **归属**:architect
- **堵点/why**:cron 条目本身结构化(形可控),但**定时直接触发、无人在环**—— 若 payload 允许自由 prompt,该字段实为不可控面。未锁前 cron 整面按不可控处置,不得穿透。
- **下一步**:盘 `hermes-home/cron/jobs.json` 现有 7 job 的 payload 形式;能否收成模板闭集。
- **引用**:[ADR 0082](adr/0082-reach-tiering-open-controlled-uncontrolled-surfaces.md) §4

### 私域不可控面(chat / founder-ambient / 记忆写入)—— 本轮只标记不做
- **状态**:📌 已记·创始人裁定本轮不做
- **归属**:创始人
- **堵点/why**:这些面的写入是**自由文本、即时、无中介**地成为 agent 的指令与身份。一次成功的 prompt injection 会污染此后**所有**任务的行为,且事后极难发现与回滚。**不接受「先开着以后再收窄」**。
- **下一步**:不做。将来要做的前置 = 把写入从「自由文本直连上下文」改造成「经中介的可审写入」(提案 → 人确认 → 落盘的两段式,或对外来内容做出处标注与信任分层)。
- **引用**:[ADR 0082](adr/0082-reach-tiering-open-controlled-uncontrolled-surfaces.md) §8

---

## 议事面(ADR 0032,proposed —— 已实现 v0/v1,产物形态待重设计)

### 议事产物从「纪要」改成「待裁决分歧清单」(核心,等创始人定 schema)
- **状态**:☐ 已调研·待拍板(2026-08-02 通读 `oc-discuss.py` + ADR 0032 后记;创始人:先记台账,以后再议)
- **归属**:创始人(定 schema)→ architect/dev
- **堵点/why**:现产物是三节自由文本 markdown(`## 共识 / ## 分歧 / ## 建议`),而且**那三节只活在 prompt 里**——无解析、无校验、无结构。这违反 OC 第一性:CLAUDE.md 要求给人的分辨率是"exception-first、一眼可决",但一份纪要**把提炼工作留给了带宽最贵的接收者**(创始人还得读完全文再自己想"我要拍什么板")。
  改成结构化分歧清单后,动作从"读一篇文章"变成"在 N 个二选一上打勾";每条含:争点 / A 方主张+理由 / B 方主张+理由 / 影响面 / 选错的代价。
  **顺带解决议事↔编排断链**:现在 memo 落卡 result + reflux 进 notebook 就没了,没有任何东西把"某张卡"和"议事 #N 的建议 3"连起来。结构化后勾选结果可直接喂 `plan_commit`,且**不违反 ADR 0032 正交红线**(派活的是创始人的勾选,不是议事原语)。
- **下一步**:定 JSON schema → 改 `_CHAIR_SYNTH` prompt + 加解析校验 → 卡上/座舱渲染。
- **引用**:[ADR 0032](adr/0032-deliberation-plane-thin-council-primitive-not-autogen.md)(仍 `proposed`,未 accept)· `brain-mcp/bridge/dispatch/oc-discuss.py`

### 议事机制的四处次要问题(与上条一并重设计,别单独动)
- **状态**:☐ 已记·待上条定调后一起改
- **堵点/why**:
  1. **终止判据反了**:chair 判 `CONSENSUS` 就早停,`DEADLOCK` 被当失败。但真需要开会的议题,"达成共识"常意味着收敛太快(一方懒得驳);挖出一条干净的分歧才是成功。chair 的职责应是判"分歧是否已清晰到可拍板"。
  2. **transcript 全量重喂**:`_PANELIST` 每轮塞 `_render(transcript)` 全文,轮数一多后发言者读到的是流水账而非"当前争点"——正是使命里说的"给太多会捞不到核心意图"。应由 chair 每轮维护**当前争点摘要**喂下一位(= 在议事内部做上下文编译,与第一性同构)。
  3. **成本结构不划算**:`rounds=4` + `check_each_round` = 1 开场 + 4 发言 + 4 判终止 + 1 纪要 = **10 次 profile 调用,40% 是纯管理开销**,且判终止和发言一样贵。可合并进发言轮或隔轮判。
  4. **`mode` 是死参数**:`_select_speaker(mode, panel, rnd)` 完全不看 `mode`,两个 choices 返回同一个东西(docstring 诚实、但 CLI 参数/卡 spec/ADR 三处仍当真选项宣传)。要么删到只剩一个,要么补 ADR 说的 `mode=auto`(chair 看 transcript 选下一个)。
- **引用**:`brain-mcp/bridge/dispatch/oc-discuss.py`(`_select_speaker` / `_PANELIST` / `_CHAIR_CHECK`)

### 议事记忆污染(ADR 0032 a 案的定时炸弹)
- **状态**:☐ 已记·不急(低频时确实无害,变高频即需处理)
- **堵点/why**:`skip_memory=False` 让每个 panelist 把辩论写进自己的长期记忆。ADR 0032 的理由是"低频开会无害"——但议事只要好用就会变高频,那时 architect 的记忆里会塞满"我在某场会上说过什么",正是 CLAUDE.md 点名的反模式③(项目细节污染全局记忆)。且该 a 案是被 CLI 限制**逼出来的**("CLI 无 skip-memory flag"),不是主动选择。
- **下一步**:给议事配专门的 ephemeral profile,或等上游给 skip-memory flag。
- **引用**:[ADR 0032](adr/0032-deliberation-plane-thin-council-primitive-not-autogen.md) Consequences §记忆模型

### oc-discuss 完成卡只写 `result` 不写 `summary`(与外部手交接同源)
- **状态**:☐ 已记·等创始人定性(是产品判断,不是 bug)
- **堵点/why**:`oc-discuss.py:190` `K.complete(card, out["memo"], expected_run_id=…)` 位置传参 = 只写 `result`,`summary` 仍为 `None`。这与 `bridge.tick` 此前的洞同形(后者已于 `10dda23` 修好)。议事纪要因此只能靠 `handoff_summary = summary if summary is not None else result` 的回退才能传到下游子卡;**回退是否真存在尚未证实**(见 handoff 单 `2026-08-02-card-handoff-verify` case B)。回退若不在,议事卡的下游子卡拿到空交接。
- **下一步**:先等 case B 结果;再定"一份议事纪要该不该当下游交接载荷"(若该,一行 `summary=out["memo"]`)。
- **引用**:`brain-mcp/bridge/dispatch/oc-discuss.py:190` · `docs/handoff/2026-08-02-card-handoff-verify/001-dev-brief.md`

---

## team 注册表清理

### 两条 session skill 入册/物化收尾
- **状态**:☐ 代码已入库待落地收尾(`claude-code-sanitize` 已注册并绑 security; `deploy-beijing-exposed` 仅提交 skill 本体,未进 active resource registry)
- **归属**:team-builder / security / devops / 创始人
- **堵点/why**:`deploy-beijing-exposed` 是部署类手艺,触碰硬门⑦,需决定是否绑定 `devops`、是否限定 `project:idea-factory`、以及北京 EXPOSED 区运行栈变更的人工 YES;当前不应以孤儿 resource 形式留在 `resources.yaml`。`team/.gen/profiles/security` 现为 root-owned,普通用户无法重生成,导致本机 `validate_roster --regen` 仍会读到旧 security resources.json。
- **下一步**:① 给 `deploy-beijing-exposed` 定 owner/scope 后再注册并绑定;② 修正/确认 `/learn` 写入器输出当前 `labels.kind` 资源形状;③ 处理 `team/.gen` 权限或用 root 重生成;④ 跑 `python3 team/materialize/model/validate_roster.py --regen`;⑤ 经硬门确认后再 `team/materialize/install/install-team.sh` 物化。
- **引用**:`team/core/skills/claude-code-sanitize.md` · `team/core/skills/deploy-beijing-exposed.md` · `team/core/resources.yaml` · `team/core/roster.yaml`


### canary 接线验证件下线(throwaway,验完删)
- **状态**:☐ 未做(接线已验完,可清)
- **归属**:CC(创始人确认后)
- **堵点/why**:`mcp-canary` 角色 + `dify-canary` 资源 + agentgateway `/mcp-canary` 路由 = 当初验"网关→L3 私域 Dify"接线的一次性件,已验通。留着是注册表噪音。**但**若"私域 Dify 去留"定为保留,dify-canary/mcp-canary 可能转正,故先等那条决策。
- **下一步**:待"私域 Dify 去留"定案 → 删 canary 三件(roster 角色 / resources 资源 / config.yaml 路由)+ 重生成 .gen。
- **引用**:`team/core/roster.yaml`(mcp-canary)· `team/core/resources.yaml`(dify-canary)· `external/gateway/agentgateway/config.yaml`(/mcp-canary)

---

## 从 research 归档收割的待办(ADR 0057 P3.4)

### notebook 自动化 Phase A 的 durable creds 续期(硬前置)
- **状态**:☐ 未做(挂 notebook-fold cron 前的硬前置)
- **归属**:CC / 创始人
- **堵点/why**:per-profile 手的 OAuth token ~8–24h 过期,headless `claude -p` 不自动续 → 定时 out-of-band 跑会 401 静默失败(2026-06-08 实测)。挂 cron 前必须先有续期机制:每次 cron 前 re-copy 宿主新鲜 creds 进 `hermes-home/profiles/notebook-manager/claude-code/.credentials.json`。
- **下一步**:① 解决 durable creds 续期 → ② 写 cron brief 喊 notebook-manager `wiki-fold`(低频)→ ③ 接 wiki-ingest/save。
- **引用**:`docs/research/notebook-learning-loop.md`(已收割,原文归档)· 记忆 `hand-claude-code-auth-via-cred-copy`

### (条件性)迁 Mac 本地部署的一次性待办
- **状态**:⏸ 冻结(当前决策=暂不迁,见 `docs/research/deployment-mac-local-migration-assessment.md`)
- **堵点/why**:仅当"24×7 在线"约束改变、决定迁 Mac 时才激活;当前不适用。
- **下一步**:若将来决定迁移,按该评估档 §八 清单执行。

> 注(P3.4 triage):`docs/research/super-team-blueprint.md` 里的 seat-validator/gen-profiles.py 待办**已过时**(seat-validator 方案已废弃,见记忆 `routing-surface-is-description-owns-retired`;gen-profiles.py 现存于 `team/materialize/compile/hermes/`),不收割。

---

## 基础设施(建议3 遗留)

### kanban.db 无备份(看板/卡/事件唯一真相只活在本机盘)
- **状态**:☐ 已知不做(创始人定夺 2026-07-03:忽略不计,留台账)
- **堵点/why**:`hermes-home/.gitignore` default-deny 未白名单 kanban.db;盘坏=看板状态蒸发(记忆/skill 有 git 备份不受影响)。修 = 备份 cron 加一行 sqlite `.backup` 或白名单放行。
- **下一步**:哪天在乎了再做;或随 infra doctor(system.yaml 清单)一并声明其"无备份"状态。
- **引用**:`hermes-home/.gitignore` · `hermes-home/scripts/backup.sh`

### 飞书 lark-refresh token 过期(refresh token expired)
- **状态**:☐ 未做(2026-07-03 迁移实测时发现;非阻塞——未在 live crontab,不自动失败)
- **归属**:创始人(需重新授权)
- **堵点/why**:`external/mcp/lark/lark-refresh.sh` 跑出 `code=20037 The refresh token has expired`。飞书 refresh token 有有效期,过期后需重新走一次授权拿新 token。当前无自动刷新在跑(该脚本不在宿主 crontab),飞书通知/lark-mcp 若依赖此 token 的能力可能受影响。
- **下一步**:重新授权飞书应用拿新 refresh token → 更新根 `.env` 的 LARK 凭证 → 手动跑一次 `bash external/mcp/lark/lark-refresh.sh` 确认 → (可选)挂宿主 crontab 定时刷新。
- **引用**:`external/mcp/lark/lark-refresh.sh` · 根 `.env`(LARK_*)· docs/hand-lark.md
