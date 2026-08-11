"""WorkItem 域的**操作接口**(ADR 0103 · A3)—— 六条 mutation 的类型化契约。

取代 `workitem/domain.yaml` 的 `resources[]`/`mutations[]`/`manager`/`disclosure`,
以及 `brain-mcp/domains/work/workitem_api.py` 里那六个手写的 `@expose` 函数。

## 与 goal / project 的**根本不同**:这个域有真正的运行期

前两个样本的写路径是纯声明层动作(读旧值 · 合并 · 落盘 · 跑校验脚本),
所以整条实现搬进 `manager.py` 就完了。**workitem 不是**:

    workitem_accept   要问 Hermes「root Card 是不是 done」· 读 Artifact Index ·
                      跑孤儿闸 · 写回执 · 算收割摘要
    workitem_cancel   要让 Hermes 作废整棵子图
    workitem_create   要建 Context 单元 · 绑 root Card

这些**不是域规则**,是运行期动作 —— 它们要网络、要 SQLite、要文件系统。
声明层的依赖面是 stdlib + PyYAML,不可能自己做。所以本模块的形状是:

    域规则(状态机 · 字段合并 · 不变量 · 幂等 · CAS)  →  在这里,由基座跑
    运行期动作(kanban · 回执 · artifact · 收割)      →  **端口**,brain-mcp 注入

`configure_ports()` 比 project 那次大得多(那次只有一个出境裁剪器),
但纪律一样:**端口不给默认实现**。没注入就响亮失败,不静默降级 ——
静默降级正是 `workitem/api.py::SchemaValidatorMissing` 那段 docstring 记的教训。

## 六条与写族 kind 的对应(A1a 纸上映射的落点)

| mutation | kind | 为什么 |
|---|---|---|
| `workitem_create` | `@write(mode="create")` | 只建不改 + `request_id` 幂等 |
| `workitem_update` | `@write` + CAS | 业务可编辑字段的 patch |
| `workitem_accept` | `@transition(sets=)` | 状态 + **那次迁移的证据**同一次落 |
| `workitem_cancel` | `@transition` | 纯状态迁移 |
| `workitem_ledger` | `@append` | 只增不改 + identity 去重 |
| `workitem_abandon` | —— | **它不写 WorkItem 的任何字段**,见下 |

**`workitem_abandon` 不在这里。** 摸排(§3.2.1 发现①)读到实现才看清:
它作废后代 Card、把 root Card 收敛成 done,**WorkItem 自己仍 `active`、仍可验收**。
那是 Hermes 看板的写,不是 WorkItem 声明的写 —— 它出现在 `mutations[]` 里,
只是因为它经 workitem 的工具面暴露。硬塞一个 kind 会让 manifest 说谎。
它留在 brain-mcp 侧,由 `workitem_operations.abandon_plan` 实现。

依赖面:stdlib。**不许 import brain-mcp。**
"""
import uuid

from domain import (ConflictError, HumanConfirmation, InvariantError, Manager,
                    ValidatorSpec, amend, append, cas, read, transition, write)
from workitem.model import LEDGER_IDENTITY, WorkItem, workitem_ref

# 写后校验(规则 8)。与既有 manifest 的 `validate_after` 逐字相同。
_VALIDATORS = (ValidatorSpec("workitem", ("workitem/workitem-ops/validate_workitems.py",)),)

# `$HERMES_HOME/oc.db:workitem` —— manifest 的 `writes` 字面量,别在别处再写一遍。
_WRITES = ("$HERMES_HOME/oc.db:workitem",)


class WriterHasWorkItemScope:
    """台账的审批政策:**有本 WorkItem 作用域的写者**即可,不要人逐条点头。

    与 `HumanConfirmation` 的分工是硬的:台账是**卡做完之后 agent 自动记的**,
    逐条要人确认等于把它变成手工活,那条链路当场断掉。
    真正需要人点头的是「这件事做完了」(accept)与「这件事不做了」(cancel)。

    闭集在 `brain-mcp/kernel/mutation_contract.py::APPROVAL_POLICIES` ——
    政策是运行期的事,声明层只引用名字。
    """

    name = "writer-has-workitem-scope"

# ── 端口 ────────────────────────────────────────────────────────────────────
#
# 每一个都是**运行期动作**:要网络 / SQLite / 文件系统。声明层给不了实现,
# 也**不给默认实现** —— 没注入就响亮失败。
_PORTS = {
    "clock": None,              # () -> ISO8601 服务端时钟
    "authorities": None,        # () -> {project_refs, goal_refs, role_refs, …} 闭集
    "context_unit": None,       # (manifest, created_by_ref) -> None,建共享 Context 单元
    "bind_root": None,          # (ref) -> manifest,建/绑 Hermes root Card
    "card_done": None,          # (manifest) -> bool,root Card 是不是 done
    "cancel_subgraph": None,    # (manifest) -> {...},作废整棵子图
    "artifact_index": None,     # (ref, artifact_index_ref) -> 校验过的 index
    "orphan_gate": None,        # () -> [问题],C1 主体终结前的孤儿闸
    "receipt": None,            # (manifest, outcome, actor, evidence_refs) -> 回执
    "harvest": None,            # (manifest) -> 收割摘要
    "board_view": None,         # (project) -> 我的板视图(Hermes 看板运行态)
    # 关单退役:把这件活的 Context 单元整体归档(ADR 0110 ①「板会真的消失」)。
    # 声明层只知道"这件活结束了该退役",**不知道单元住在哪** —— 那是运行期布局,归端口。
    "retire_context": None,     # (manifest) -> {ok, path?} | {ok: False, error}
}


def _retire_context(saved):
    """关单退役:归档这件活的 Context 单元。**失败不回滚关单,但必须可见。**

    判据与本文件 accept 那两半的失败处置同源(ADR 0100 ⑤):
    活**确实**关掉了,归档只是卫生动作 —— 让它把一次成功的关单弹回去是惩罚错对象。
    但也**不能静默吞掉**:归档没做成 = 那块板还留在所有热路径里,
    而这正是 ADR 0110 要治的那个伤。所以吞成 warning 并原样端回给调用方。
    """
    port = _PORTS.get("retire_context")
    if port is None:
        return {"ok": False, "error": "retire_context 端口未注入"}
    try:
        return port(saved)
    except Exception as error:                                  # noqa: BLE001
        return {"ok": False, "error": "%s: %s" % (type(error).__name__, str(error)[:180])}


def configure_ports(**kw):
    """brain-mcp 在注册期注入运行期动作。**未知端口名当场拒** —— 打错一个字
    而被静默忽略,后果是那条闸在生产里悄悄不生效。"""
    unknown = sorted(set(kw) - set(_PORTS))
    if unknown:
        raise KeyError("未知端口:%s(可用:%s)" % (unknown, sorted(_PORTS)))
    _PORTS.update(kw)


def _port(name):
    port = _PORTS.get(name)
    if port is None:
        raise RuntimeError(
            "%s 端口未注入 —— 它是运行期动作,声明层不自带第二份实现(ADR 0103)。"
            "brain-mcp 应在 wiring 里 configure_ports(%s=…)" % (name, name))
    return port


def _now():
    return _port("clock")()


def _foreign_key_errors(row):
    """跨域外键闭集。**不在 model.py 里** —— 那要查别的域的活数据,
    而声明层的依赖方向是 brain-mcp → domain → citizen,反过来引就成环。

    与 `Project.area` 的处理同构:形状归字段修饰,存在性归写路径。
    """
    known = _port("authorities")()
    errors = []
    project_refs = known.get("project_refs")
    if project_refs is not None and row.get("project_ref") not in set(project_refs):
        errors.append("unknown project_ref: %s" % row.get("project_ref"))
    goal_refs = known.get("goal_refs")
    for ref in row.get("goal_refs") or []:
        if goal_refs is not None and ref not in set(goal_refs):
            errors.append("unknown goal_ref: %s" % ref)
    policy = row.get("execution_policy") or {}
    role_refs = known.get("role_refs")
    if role_refs is not None:
        coordinator = policy.get("coordinator_role_ref")
        wanted = (set(policy.get("required_role_refs") or [])
                  | set(policy.get("allowed_role_refs") or [])
                  | ({coordinator} if coordinator else set()))
        errors.extend("unknown role_ref: %s" % ref
                      for ref in sorted(wanted - set(role_refs)))
    hand_refs = known.get("hand_refs")
    if hand_refs is not None:
        wanted = (set(policy.get("preferred_hand_refs") or [])
                  | set(policy.get("allowed_hand_refs") or []))
        errors.extend("unknown hand_ref: %s" % ref
                      for ref in sorted(wanted - set(hand_refs)))
    workflow_refs = known.get("workflow_refs")
    workflow = policy.get("workflow_ref")
    if workflow and workflow_refs is not None and workflow not in set(workflow_refs):
        errors.append("unknown workflow_ref: %s" % workflow)
    # 板归属的**项目板那一半**。自己的板 `kanban://<id>` 由 model 的不变量判;
    # 项目板要查别的域,所以在这里。两种归属都合法(ADR 0087 修订)——
    # Hermes 没有跨板搬卡的原语,所以存量 WorkItem 的 root card 永远留在项目板上,
    # 混合模式是**永久**的。写成等式会让存量在每次写上失败,即整体冻死。
    boards = known.get("board_refs_by_project")
    if boards is not None:
        board = (row.get("runtime") or {}).get("board_ref")
        # 「自己的板」= 与 `context.root_ref` 同一个单元(`kanban://` 换 `work://` 的 scheme,
        # 路径逐字相同)。
        #
        # ⚠️ 2026-08-11 订正(ADR 0112 收尾复查发现):这里原来把"自己的板"算成
        # `kanban://<id>`(单段,只有 workitem_id,不带 project、不带 `-<title_slug>`)——
        # 那是 Hermes 板名的形状。新后端的板是 `<project>/<unit>` 两段,且板**就是**
        # WorkItem 的 Context 单元(`backlog_dir` 嵌在 `unit_dir` 里,ADR 0110 §4-3),
        # 于是"自己的板"不该是独立算出来的第二份真相,而该**直接等于** `context.root_ref`
        # 的路径部分 —— 两个字段本就必须指向同一个单元,算两次只会算出两个答案。
        root_ref = str((row.get("context") or {}).get("root_ref") or "")
        allowed = set()
        if root_ref.startswith("work://"):
            allowed.add("kanban://" + root_ref[len("work://"):])
        if boards.get(row.get("project_ref")):
            allowed.add(boards[row["project_ref"]])
        if board not in allowed:
            errors.append("runtime.board_ref must be the WorkItem's own board "
                          "or the Project board")
    return errors


def _derive_id(created_by_ref, request_id):
    """`wi_<hex>`。给了 `request_id` 就**确定性派生** —— 重放算出同一个 id,
    于是撞上同一条既有记录,`mode="create"` 的幂等分支才有的判。
    """
    if request_id is None:
        return "wi_%s" % uuid.uuid4().hex
    try:
        request = uuid.UUID(str(request_id))
    except (ValueError, TypeError, AttributeError) as error:
        raise InvariantError("request_id must be a UUID") from error
    return "wi_%s" % uuid.uuid5(uuid.NAMESPACE_URL,
                                "%s\0%s" % (created_by_ref, request)).hex


def _title_slug(value):
    import re
    slug = re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")
    return slug[:48].strip("-") or "workitem"


class WorkItemManager(Manager, owns=[WorkItem], profile="workitem-manager",
                      domain="workitem",
                      manifest={
                          "title": "WorkItem",
                          "summary": "业务工作项、验收、关注点台账与执行图绑定的运行态资源域。",
                          "truth_kind": "sqlite-store",
                          "truth_paths": ["$HERMES_HOME/oc.db:workitem"],
                          # ⚠️ 两份 schema.json **仍在 truth 里** —— G8 还没删它们,
                          #    manifest 少列一个就是说假话。删掉那天这两行跟着删。
                          "truth_extra_paths": ["workitem/core/workitem.schema.json",
                                                "workitem/core/artifact-index.schema.json",
                                                "workitem/core/labels.yaml"],
                          "public_read_boundary": "workitem/model.py",
                          "providers": ["brain-mcp/app/board_resources.py"],
                          "api_bindings": ["brain-mcp/app/board_resources_api.py"],
                          "mutation_api_binding": "brain-mcp/domains/work/workitem_api.py",
                          # 治理面(⑥),类说不出来的那几项 —— 逐字来自迁移前的手写 manifest
                          "hand": "hermes",
                          "skills": ["workitem-governance"],
                          # ★ 2026-08-11:把守着本次公民迁移的三个闸**声明进来**。
                          #   它们此前只在有人手动想起来时才跑 —— 既不在 CI、
                          #   也不在任何域的 `ops.validate` 里,而它们守的是:
                          #     selftest_model        117 条:类是 schema 的超集(ADR 0108 的依据)
                          #     selftest_manager       35 条:五种写 kind 的语义
                          #     selftest_citizen_path       :**直写路径恒为零**(回归闸)
                          #   `ops.validate` 会与 `revalidate=` 派生的那条**合并**,不是替换。
                          "ops": {"validate": [
                              "python3 workitem/workitem-ops/selftest_model.py",
                              "python3 workitem/workitem-ops/selftest_manager.py",
                              "python3 workitem/workitem-ops/selftest_citizen_path.py",
                          ]},
                          "commands": [{"name": "work",
                                        "purpose": "explicit-domain-entry",
                                        "phases": ["inspect", "intake", "plan",
                                                   "accept", "abandon"],
                                        "status": "implemented"}],
                          "disclosure_l2": ["workitem://{project}/{workitem}"],
                          # 读面 façade:在手面上(ADR 0084 intake 三件),但不改 truth
                          "extra_l3_tools": ["workitem_get", "workitem_list"],
                          # ── 手写注册的门面工具(lane-b B4 G7 加的 `extra_mutations` 格)──
                          #
                          # `workitem_ledger` 是**一个工具、两件事**:给 `entries` 是追加、
                          # 给 `ack` 是盖回执。裁决 A 的同一个形状 —— façade 留在
                          # `workitem_api.py`,底下 `ledger_append`(@append)与
                          # `ledger_ack`(@amend)都是 `exposure="internal"`。
                          #
                          # 两个都上工具面就等于给手的 LLM 同一件事两个动词;
                          # 而不登记这一条,manifest 就不再说「手面上那个动词能改台账」。
                          #
                          # `workitem_abandon` 也在这里 —— 它**不写 WorkItem 的任何字段**
                          # (作废后代 Card、root 收敛成 done,WorkItem 自己仍 active),
                          # 所以它不是任何一种写 kind;但它确实经 workitem 的工具面暴露,
                          # manifest 得如实说它在。
                          "extra_mutations": [{
                              "name": "workitem_ledger",
                              "kind": "append-audit",
                              "writes": ["$HERMES_HOME/oc.db:workitem"],
                              "forbidden_fields": [],
                              # ⚠️ **不是人工确认**:台账是卡做完之后 agent 自动记的,
                              #    逐条要人点头等于把它变成手工活,那条链路当场断掉。
                              "approval": "writer-has-workitem-scope",
                              "tool": "workitem_ledger",
                              "api_binding": "brain-mcp/domains/work/workitem_api.py",
                              "implemented_by": "brain-mcp/domains/work/workitem_api.py",
                              "command_exposure": "hidden",
                              "validate_after": [
                                  "python3 workitem/workitem-ops/validate_workitems.py"],
                              "status": "implemented",
                          }, {
                              "name": "workitem_abandon",
                              "kind": "converge-plan",
                              "writes": ["$HERMES_HOME/oc.db:workitem"],
                              "forbidden_fields": [],
                              "approval": "explicit-human-confirmation",
                              "tool": "workitem_abandon",
                              "api_binding": "brain-mcp/domains/work/workitem_api.py",
                              # 指工具**定义**处而不是它转调的 `workitem_operations.abandon_plan`
                              # —— 可追溯闸按名字在文件里找,而那边的函数叫 `abandon_plan`。
                              "implemented_by": "brain-mcp/domains/work/workitem_api.py",
                              "command_exposure": "l3",
                              "validate_after": [
                                  "python3 workitem/workitem-ops/validate_workitems.py"],
                              "status": "implemented",
                          }],
                      }):
    """业务工作项 —— 一件活的范围、验收判据、关注点台账与执行图绑定。"""

    # ── 读 ───────────────────────────────────────────────────────────────
    @read(address="workitem://{project}/{workitem}", visibility="scoped",
          title="WorkItem", status="planned")
    def workitem(self, project, workitem):
        """一件 WorkItem 的完整声明 + 有界的执行摘要。

        **状态是 planned** —— 今天的读面仍是 `workitem_get`/`workitem_list` 两个 tool,
        resource 化待下一阶段(与既有 manifest 逐字一致,这次迁移不动读面)。
        """
        return WorkItem.get(workitem_ref("project://%s" % project, workitem)).to_dict()

    @read(address="board://{project}/mine", visibility="scoped",
          name="board-mine", title="我的板")
    def board_mine(self, project):
        """当前调用者在某项目下的活板视图。

        ★ 板是 WorkItem 的**执行绑定**(`runtime.board_ref`),所以 `board://` 归本域
        (ADR 0101 自 `execution/domain.yaml` 迁入:那个域只有一份 manifest、没有 core/,
        truth 在 Hermes kanban 不在 OC —— 它不是一级公民,是 ③ 控制面的 adapter)。

        实现留在 `brain-mcp/app/board_resources.py`:它读 Hermes 看板的**运行态**,
        声明层不该知道 kanban 存在。这里只声明地址与可见度。
        """
        return _port("board_view")(project)

    # ── 写:建 ────────────────────────────────────────────────────────────
    @write(target=WorkItem,
           fields=("project_ref", "title", "objective", "goal_refs", "success_criteria",
                   "constraints", "labels", "execution_policy", "autonomy", "ask"),
           mode="create", idempotency="request_id", key_source="derived",
           injected=("created_by_ref",),
           idempotent_on=("project_ref", "title", "objective", "goal_refs",
                          "success_criteria", "constraints", "ask", "labels",
                          "context", "execution_policy", "created_by_ref"),
           approval=HumanConfirmation, revalidate=_VALIDATORS, writes=_WRITES)
    def workitem_create(self, project_ref=None, title=None, objective=None,
                        goal_refs=None, success_criteria=None, constraints=None,
                        labels=None, execution_policy=None, autonomy=None, ask=None,
                        request_id=None, created_by_ref="principal://founder"):
        """建一件 WorkItem 并幂等地绑上它的 Hermes root Card。

        `ask`(ADR 0095)= `/ask` 的产物:人的**原话**(一字不改)、这件事成立所依赖的
        **前提**、以及验收的**反例**。**可省** —— 没跑 `/ask` 直接 `/do` 是合法路径,
        与 goal 缺失同一条纪律:不阻塞,只是这件活少一份锚。

        归属**恒来自调用者**,不接受参数指定 —— 能指定别人 = 能替别人建活,
        而 owner 是后面所有过滤的根。
        """
        workitem_id = _derive_id(created_by_ref, request_id)
        ref = workitem_ref(project_ref, workitem_id)
        now = _now()
        policy = dict(execution_policy or {})
        for name, empty in (("coordinator_role_ref", None), ("required_role_refs", []),
                            ("allowed_role_refs", []), ("preferred_hand_refs", []),
                            ("allowed_hand_refs", []), ("workflow_ref", None)):
            policy.setdefault(name, [] if empty == [] else None)
        slug = str(project_ref or "").replace("project://", "", 1)
        # 一个 WorkItem 一块板(ADR 0087 修订),而板**就是**它的 Context 单元
        # (`backlog_dir` 嵌在 `unit_dir` 里,ADR 0110 §4-3)—— 两个 ref 必须共享同一个
        # `<project>/<unit>`,否则 `board_ref` 指向一个不存在的 Backlog project。
        #
        # ⚠️ 2026-08-11 订正(ADR 0112 收尾复查发现):这里原来把 `board_ref` 单独算成
        # `kanban://<workitem_id>`(单段,没有 project、没有 `-<title_slug>` 后缀),
        # 与 `context.root_ref` 的单元名(`<workitem_id>-<title_slug>`)**不是同一个单元**。
        # 后果是 `bind_root` 每次都会在 `_split()` 处 ValueError(新后端的板要求两段),
        # 落 `binding_state="failed"` —— **每一件 WorkItem 都绑不上 root 卡**,
        # 且不崩、不报到人面前。原注释「`wi_<hex>` 天然满足 pattern,板不需要显式创建」
        # 是 Hermes 时代的事实,在新后端下两条都不成立了(板必须两段;必须显式 init,
        # 见 `workitem_service.bind_root` 的 `ensure_board`)。
        unit = "%s-%s" % (workitem_id, _title_slug(title))
        server = {
            "schema_version": 1,
            "id": workitem_id,
            "context": {"root_ref": "work://%s/%s" % (slug, unit),
                        "revision": None},
            "runtime": {"board_ref": "kanban://%s/%s" % (slug, unit),
                        "root_card_ref": None, "binding_state": "pending",
                        "last_error": None},
            # ⚠️ `status` 与 `artifact_index_ref` **不在这里** —— 它们是 `transition_only`,
            #    新建时由字段自己的默认值落("active" / None)。`server=` 只收
            #    `server_managed`,基座在 `_merge` 里挡着:能被"建"设的状态字段
            #    等于状态机有第二个入口。
            "created_by_ref": created_by_ref,
            "planner_ref": None,
            "created_at": now,
            "updated_at": now,
            "revision": 1,
        }
        changes = {"project_ref": project_ref, "title": title, "objective": objective,
                   "goal_refs": list(goal_refs or []),
                   "success_criteria": list(success_criteria or []),
                   "constraints": list(constraints or []),
                   "labels": labels, "execution_policy": policy,
                   "autonomy": autonomy, "ask": ask or None}
        # 台账恒从空开始:它记的是**卡做完之后**发生的事,建的时候一条都不该有。
        # 不用显式给 —— `ledger` 声明了 `factory=list`,`_merge` 在新建时落它的默认值。
        # 显式塞进 `changes` 会被拒(它不在 `@write` 的 fields 里,而那是对的:
        # 台账只能经 `@append` 长)。
        self._reject_unknown_refs({**server, **changes, "ledger": []})
        result = WorkItem.create(ref, changes, server=server)
        if result["deduped"]:
            return {**result, "workitem": result["entry"]}
        _port("context_unit")(result["entry"], created_by_ref)
        return {**result, "workitem": _port("bind_root")(ref)}

    # ── 写:改 ────────────────────────────────────────────────────────────
    @write(target=WorkItem,
           fields=("title", "objective", "goal_refs", "success_criteria", "constraints",
                   "labels", "execution_policy", "autonomy", "ask"),
           precondition=cas("revision", "expected_revision"),
           approval=HumanConfirmation, revalidate=_VALIDATORS, writes=_WRITES)
    def workitem_update(self, workitem_ref, title=None, objective=None, goal_refs=None,
                        success_criteria=None, constraints=None, labels=None,
                        execution_policy=None, autonomy=None, ask=None,
                        expected_revision=None):
        """CAS 改**业务可编辑**字段。执行绑定(`runtime`)不对客户端开放。

        终态的 WorkItem 不可改 —— 那是 `status` 的 `transition_only` 与本方法
        前置共同保证的:改一件已经关掉的活,改的是历史。
        """
        self._require_active(workitem_ref, expected_revision)
        changes = {"title": title, "objective": objective, "goal_refs": goal_refs,
                   "success_criteria": success_criteria, "constraints": constraints,
                   "labels": labels, "execution_policy": execution_policy,
                   "autonomy": autonomy, "ask": ask}
        self._reject_unknown_refs({**WorkItem.get(workitem_ref).to_dict(),
                                   **{k: v for k, v in changes.items() if v is not None}})
        return WorkItem.upsert(workitem_ref, changes, expected_revision,
                               server={"updated_at": _now(),
                                       "revision": expected_revision + 1})

    # ── 写:台账 ──────────────────────────────────────────────────────────
    @append(target=WorkItem, into="ledger", identity=LEDGER_IDENTITY, entries="entries",
            exposure="internal", precondition=cas("revision", "expected_revision"),
            approval=WriterHasWorkItemScope, revalidate=_VALIDATORS, writes=_WRITES)
    def ledger_append(self, workitem_ref, entries=None, expected_revision=None, card_ref=None):
        """关注点台账(ADR 0095)—— **用人当初写下的话**记录每条关注点怎样了。

        这是链路上**唯一一份写给人的摘要**。所以纪律是**词汇约束而不是"讲简单点"**:
        `one_line` 的主语必须是用户原词,实现层名词只许出现在 `evidence_ref`。

        **四态闭集**:`met` 这条成立了 · `shifted` 还成立但代价/形状变了 ·
        `broken` 被现实推翻了(→ `/next`)· `new` 干活中冒出来、当初没想到的。

        `workitem_ref` 必须锚定意图里已有的条目,**孤儿条目会被拒** —— 那正是本台账要消灭的:
        一段讲 agent 干了什么、而不是讲人在意什么的摘要。

        只增不改:同一条关注点可以先 `shifted` 后 `broken`,两条都留着,因为
        "它是怎么一步步变坏的"正是人补上理解的那部分。同一条重放是幂等的。
        `at` 由**服务端时钟**填、`acked` 恒从 False 起 —— 一条判定不能自称人已经看过。
        """
        self._require_active(workitem_ref, expected_revision)
        # ⚠️ 未知字段**拒**,不是悄悄丢。下面这个投影只取五个键 —— 光靠它,
        #    调用方多写的 `severity` 会被静默扔掉,而它以为自己记上了。
        #    旧 service 这条是拒的(schema `additionalProperties: false`),
        #    搬实现不能把"拒"降级成"丢"。
        allowed = {"ref", "verdict", "one_line", "evidence_ref", "card_ref"}
        for entry in (entries or []):
            if not isinstance(entry, dict):
                continue
            unknown = sorted(set(entry) - allowed)
            if unknown:
                raise InvariantError("台账条目有未知字段:%s(允许:%s)"
                                     % (unknown, sorted(allowed)))
        rows = [{"ref": e.get("ref"), "verdict": e.get("verdict"),
                 "one_line": e.get("one_line"), "evidence_ref": e.get("evidence_ref"),
                 "card_ref": e.get("card_ref") or card_ref}
                for e in (entries or []) if isinstance(e, dict)]
        # ⚠️ `bump=` 不能省:追加也是一次整行替换,`WorkItemStore.replace()` 要求
        #    revision 恰好 +1。缺了它,真 store 上每一次追加都会被拒
        #    (内存假件不校验,所以选测一直是绿的 —— 2026-08-10 接门面时才炸出来)。
        return WorkItem.append(workitem_ref, rows, expected_revision,
                               server_fields={"acked": False, "at": _now()},
                               bump={"updated_at": _now(),
                                     "revision": expected_revision + 1})

    @amend(target=WorkItem, into="ledger", select="indexes", sets=("acked",),
           exposure="internal", precondition=cas("revision", "expected_revision"),
           approval=WriterHasWorkItemScope, revalidate=_VALIDATORS, writes=_WRITES)
    def ledger_ack(self, workitem_ref, indexes=None, expected_revision=None):
        """把若干 `broken` 条目标记为人已处理(`/next` 第 5 类的收尾动作)。

        **`exposure="internal"`** —— 手面上的动词仍是 `workitem_ledger` 那一个
        (给 `entries` 是追加、给 `ack` 是标记)。裁决 A 的同一个形状:
        façade 留在 brain-mcp,底下是两个 typed 写。两个都上工具面就等于给手的 LLM
        同一件事两个动词,而那正是要压的边界熵。

        **只允许 `broken`**:其余三档本来就不打断人,ack 它们没有意义 ——
        而**静默跳过比报错更糟**(人会以为自己 ack 掉了一条 broken,实际那条还在队列里)。
        """
        self._require_active(workitem_ref, expected_revision)

        def only_broken(row):
            if row.get("verdict") != "broken":
                raise InvariantError("只有 broken 条目需要 ack;这条是 %s" % row.get("verdict"))

        return WorkItem.amend(workitem_ref, indexes, {"acked": True}, expected_revision,
                              guard=only_broken,
                              bump={"updated_at": _now(),         # 同 `ledger_append`
                                    "revision": expected_revision + 1})

    # ── 写:溯源 ──────────────────────────────────────────────────────────
    @write(target=WorkItem, fields=(), injected=("planner_ref",), exposure="internal",
           # `approval` **不能省**:`mutation_contract.require()` 只认闭集里的政策名,
           # 缺了它经 `call_write` 一调就抛 —— 而 `plan_tools` 外面那层 `except Exception`
           # 会把它吞成 `{"recorded": False}`,溯源**静默不写**。
           # 政策同台账:机器在落卡路径上自动记的,逐条要人点头等于把链路掐断。
           approval=WriterHasWorkItemScope,
           revalidate=_VALIDATORS, writes=_WRITES)
    def record_planner(self, workitem_ref, planner_ref=None):
        """记下**谁把这件活拆成了 Card DAG**(ADR 0089 ③)。

        `fields=()` + `injected=("planner_ref",)` 不是绕路,是这个写的真实形状:
        `planner_ref` 是 **server_managed + write_locked**,经 `server=` 落,
        **没有任何业务字段可改**。类创建期的闸也是这么判的 —— 把它写进 `fields=`
        会被当场拒(「暴露 write-locked 字段」),而那条拒得对。
        `injected=` 的语义正好:**由宿主(落卡路径)给、永不上工具面**。它与 `workitem_update` 是两回事 ——
        后者收的是业务可编辑字段(范围/验收/策略),而规划者是**溯源**,
        由落卡路径写、不由人 patch。放进 `fields=` 就等于谁都能把「谁拆的」改成任何人。

        为什么不是 identity:`IDENTITY_FIELDS` 是冻结集,进去就永不可改;
        而规划者**可变**(重拆就换人),必须留在外面。
        同理它不复用 `created_by_ref`:owner 是租户不变式(恰好一个、永不共享),
        planner 是能力绑定;合并了就无法表达「A 帮 B 拆 B 的活」。

        幂等:已经是这个规划者就直接返回,**不白涨一个 revision**
        (重试/重复落卡是常态)。终态不再接受任何写 —— 与其余写同一条纪律。

        `exposure="internal"`:它没有工具面,调用方是 `plan_tools` 的落卡路径。
        """
        row = WorkItem.get(workitem_ref).to_dict()
        if row.get("planner_ref") == planner_ref:
            return {"ok": True, "entry": row, "deduped": True}
        self._require_active(workitem_ref, None)
        return WorkItem.upsert(workitem_ref, {}, row["revision"],
                               server={"planner_ref": planner_ref,
                                       "updated_at": _now(),
                                       "revision": row["revision"] + 1})

    # ── 写:执行绑定 ──────────────────────────────────────────────────────
    @write(target=WorkItem, fields=(),
           injected=("binding_state", "root_card_ref", "last_error"),
           exposure="internal", precondition=cas("revision", "expected_revision"),
           approval=WriterHasWorkItemScope,     # 同上:saga 的持久化不该等人点头
           revalidate=_VALIDATORS, writes=_WRITES)
    def bind_runtime(self, workitem_ref, binding_state=None, root_card_ref=None,
                     last_error=None, expected_revision=None):
        """落**执行绑定**的结果(saga 的持久化那一步)。

        `runtime` 是 server_managed + write_locked —— 工具面永远碰不到它,
        写它的只该是绑定过程本身。故与 `record_planner` 同型:
        `fields=()` + `injected=`,值经 `server=` 落。

        ⚠️ **失败态也要落**,而且要落得durable:`binding_state="failed"` + `last_error`
        正是这个 saga 的恢复点 —— 下一次 `bind_root` 靠它知道上回走到哪、
        marker 卡是不是已经落了。所以这个写既服务成功路径也服务失败路径。

        幂等:CAS 撞车时,若并发方已经写成**同一个绑定结果**,那不是冲突 ——
        重试/重复落卡是常态,同一个结果写两遍不该炸(旧实现同款语义)。
        """
        row = WorkItem.get(workitem_ref).to_dict()
        runtime = {**(row.get("runtime") or {}),
                   "root_card_ref": root_card_ref,
                   "binding_state": binding_state,
                   "last_error": last_error}
        try:
            return WorkItem.upsert(workitem_ref, {}, expected_revision,
                                   server={"runtime": runtime, "updated_at": _now(),
                                           "revision": expected_revision + 1})
        except ConflictError:
            current = (WorkItem.get(workitem_ref).to_dict().get("runtime") or {})
            if (current.get("binding_state") == binding_state
                    and current.get("root_card_ref") == root_card_ref
                    and current.get("last_error") == last_error):
                return {"ok": True, "deduped": True,
                        "entry": WorkItem.get(workitem_ref).to_dict()}
            raise

    # ── 迁移:验收 ────────────────────────────────────────────────────────
    @transition(target=WorkItem, state_field="status", to="accepted", from_=("active",),
                sets=("artifact_index_ref",),
                precondition=cas("revision", "expected_revision"),
                approval=HumanConfirmation, revalidate=_VALIDATORS, writes=_WRITES)
    def workitem_accept(self, workitem_ref, artifact_index_ref=None, expected_revision=None):
        """盖章 —— 这件活做完了,证据是这份 Artifact Index。

        `artifact_index_ref` 走 `sets=` 而不是拆成第二次写:拆开会留下一个
        「已 accepted 但还没有 index」的中间态,而那个状态被
        `WorkItem.accepted_requires_evidence` 判为非法 —— **拆了根本落不下去**。

        四道运行期前置(全部经端口,顺序即既有实现):
        ① root Card 必须 done  ② 孤儿闸  ③ index 属于本项目  ④ index 指回本 WorkItem
        """
        row = WorkItem.get(workitem_ref).to_dict()
        if not _port("card_done")(row):
            # 旧 `workitem_operations.accept` 这条是 `WorkItemConflict` —— 它说的是
            # 「执行态还没到」,不是「你传错了」,所以是 conflict 不是 validation。
            raise ConflictError("root Card must be done before WorkItem acceptance")
        # ★ 孤儿闸(ADR 0100 ⑤):WorkItem 是 C1 主体,accept = 主体终结。终结时该主体下
        #   每条 carrier 必须命中 promote_to 或 evict,否则它的结论会**静默消失**。
        #   放在状态迁移**之前** —— 拦住的是「还没落盘」,不是「已经落了再回滚」。
        #   ⚠️ 它拦的是**声明缺陷**不是人的判断(ADR 0062:关单是汇总不是门,判断权在人)。
        for problem in _port("orphan_gate")():
            raise InvariantError(problem)
        slug = row["project_ref"][len("project://"):]
        if not str(artifact_index_ref or "").startswith(
                ("work://%s/" % slug, "repo://%s/" % slug)):
            raise InvariantError("Artifact Index must belong to the WorkItem Project")
        index = _port("artifact_index")(workitem_ref, artifact_index_ref)
        if index.get("workitem_ref") != workitem_ref:
            raise InvariantError("Artifact Index belongs to another WorkItem")

        result = WorkItem.transition(
            workitem_ref, expected_revision, sets={"artifact_index_ref": artifact_index_ref},
            bump={"updated_at": _now(), "revision": expected_revision + 1})
        saved = result["entry"]
        receipt = _port("receipt")(saved, "accepted", "workitem-runtime",
                                  [(saved.get("runtime") or {}).get("root_card_ref"),
                                   artifact_index_ref])
        # ★ 两个动作的失败处置**必须不同**(ADR 0100 ⑤),否则拆了等于没拆:
        #   compact 那半失败 = 根变胖,**可见可回滚** → 吞成 warning,关单继续。
        #   promote 那半失败 = 结论**静默丢失**,不可见 → 由上面的孤儿闸在迁移前阻断。
        try:
            harvest = _port("harvest")(saved)
        except Exception as error:                              # noqa: BLE001
            harvest = {"error": "%s: %s" % (type(error).__name__, error)}
        return {**result, "workitem": saved, "receipt": receipt, "harvest": harvest,
                "retired": _retire_context(saved)}

    # ── 迁移:取消 ────────────────────────────────────────────────────────
    @transition(target=WorkItem, state_field="status", to="canceled", from_=("active",),
                # 座舱专属(ADR 0084):工具在,但不进 L3 阶段档 —— 手不该在
                # 「这一步能做什么」里看见「把这件事取消掉」。
                exposure="hidden",
                precondition=cas("revision", "expected_revision"),
                approval=HumanConfirmation, revalidate=_VALIDATORS, writes=_WRITES)
    def workitem_cancel(self, workitem_ref, expected_revision=None):
        """取消 —— 连同 Hermes 上整棵 Card 子图一起作废。

        子图作废在状态迁移**之前**:归档失败就整件不迁,不留「WorkItem 已 canceled
        但卡还在跑」的错配。
        """
        row = WorkItem.get(workitem_ref).to_dict()
        execution = _port("cancel_subgraph")(row)
        if execution.get("error") or execution.get("failed"):
            # 子图没作废掉 → 整件不迁(不留「WorkItem 已 canceled 但卡还在跑」的错配)。
            # 用 ConflictError:它是**执行态与本次迁移不一致**,不是服务挂了 ——
            # 报成 runtime-unavailable 会让调用方去盲重试。
            raise ConflictError(execution.get("error")
                                or "failed to archive Cards: %s" % execution["failed"])
        result = WorkItem.transition(
            workitem_ref, expected_revision,
            bump={"updated_at": _now(), "revision": expected_revision + 1})
        saved = result["entry"]
        receipt = _port("receipt")(saved, "canceled", "workitem-runtime",
                                   [(saved.get("runtime") or {}).get("root_card_ref")])
        return {**result, "workitem": saved, "execution": execution, "receipt": receipt,
                "retired": _retire_context(saved)}

    # ── 内部 ─────────────────────────────────────────────────────────────
    def _require_active(self, workitem_ref, expected_revision):
        """终态不可改。**在写路径的最前面** —— 让「改一件已关掉的活」在读到旧值时就弹回。"""
        row = WorkItem.get(workitem_ref).to_dict()
        if row.get("status") != "active":
            # ⚠️ 用 `ConflictError` 不用裸 `RuntimeError`:边界按**异常族**翻错误码,
            #    裸 RuntimeError 会被当成"运行期挂了",于是「改一件已关掉的活」
            #    对外报成 `workitem-runtime-unavailable` 而不是 `conflict`
            #    —— 旧 service 这条一直是 `WorkItemConflict`,不能在搬实现时丢掉。
            raise ConflictError("terminal WorkItem is immutable")
        return row

    def _reject_unknown_refs(self, row):
        errors = _foreign_key_errors(row)
        if errors:
            raise InvariantError("; ".join(errors))
