"""WorkItem business service: draft compilation, authority checks, and CAS updates."""

import copy
import glob
import os
import uuid

import yaml

import _repo
from ports import PortSet
import workitem_model as MODEL
import workitem_operations as OPS
from workitem_errors import WorkItemConflict, WorkItemError, WorkItemValidationError
from workitem_store import WorkItemStore


CREATE_FIELDS = MODEL.CREATE_FIELDS
UPDATE_FIELDS = MODEL.UPDATE_FIELDS


def _default_project_read(slug):
    root = os.environ.get("OC_PROJECTS_ROOT")
    if not root:
        return {}
    path = os.path.join(os.path.abspath(os.path.expanduser(root)), str(slug or ""), "project.yaml")
    try:
        with open(path, encoding="utf-8") as stream:
            document = yaml.safe_load(stream) or {}
    except (OSError, yaml.YAMLError):
        return {}
    return document if isinstance(document, dict) else {}


_PORTS = PortSet(project_read=_default_project_read)


def configure_ports(**ports):
    _PORTS.configure(**ports)


def register_kanban_factory(fn):
    configure_ports(kanban_factory=fn)


def register_record_append(fn):
    configure_ports(record_append=fn)


def register_memory_ports(*, parse_work_ref=None, resolve=None, create_unit=None):
    configure_ports(memory_parse_work_ref=parse_work_ref,
                    memory_resolve=resolve,
                    memory_create_unit=create_unit)


def register_project_read(fn):
    configure_ports(project_read=fn)


def utc_now():
    return MODEL.utc_now()


def title_slug(value):
    return MODEL.title_slug(value)


def live_authorities():
    project_model = _repo.project_api()
    goal_model = _repo.goal_api()
    team_api = _repo.team_api()
    infra_api = _repo.infra_api()
    projects = project_model.Project.normalized()
    roster = team_api.roster()
    workflow_refs = set()
    for path in glob.glob(os.path.join(_repo.REPO, "workflows", "*.yaml")):
        document = yaml.safe_load(open(path, encoding="utf-8")) or {}
        name = document.get("name") or os.path.splitext(os.path.basename(path))[0]
        workflow_refs.add("workflow://%s" % name)
    return {
        "project_refs": project_model.Project.refs(),
        # ⚠️ **只收活目标**(ADR 0106)。原来是 `Goal.keys()` 全量 —— 于是
        #    一件新 WorkItem 可以挂到一个已经 `dropped` 的目标上,而那正是
        #    goal 的 status 存在要防的。`Area.keys(status="active")` 一直是这么做的,
        #    goal 与 project 这次跟上。
        "goal_refs": {"goal://%s" % slug for slug in goal_model.Goal.keys(status="active")},
        "role_refs": {"agent://%s" % role["name"] for role in roster.get("roles", [])
                      if role.get("name")},
        "hand_refs": infra_api.hand_refs(),
        "workflow_refs": workflow_refs,
        "board_refs_by_project": {
            "project://%s" % item["slug"]: "kanban://%s" % (item.get("board") or item["slug"])
            for item in projects
        },
    }


class WorkItemService:
    def __init__(self, store=None, authority_provider=None, clock=None, kanban=None,
                 artifact_loader=None, receipt_writer=None):
        self.store = store or WorkItemStore()
        self.contract = self.store.contract
        self.authority_provider = authority_provider or live_authorities
        self.clock = clock or utc_now
        self._kanban = kanban
        self.artifact_loader = artifact_loader or self._load_artifact_index
        self.receipt_writer = receipt_writer

    def kanban(self):
        if self._kanban is None:
            self._kanban = _PORTS.require(
                "kanban_factory", "kanban factory 未注入 —— 检查 app/wiring.py")()
        return self._kanban

    def _write_receipt(self, manifest, outcome, actor, evidence_refs):
        try:
            writer = self.receipt_writer
            if writer is None:
                writer = _PORTS.get("record_append")
            if writer is None:
                return {"ok": False, "error": "records append 未注入"}
            return writer(
                "workitem:%s:%s" % (manifest["id"], outcome),
                "workitem",
                manifest["updated_at"],
                actor,
                [self.contract.workitem_ref(manifest["project_ref"], manifest["id"]),
                 manifest["project_ref"]],
                outcome,
                evidence_refs,
            )
        except Exception as error:  # noqa: BLE001 -- receipt outage must not roll back business truth
            return {"ok": False, "error": "%s: %s" % (type(error).__name__, str(error)[:180])}

    @staticmethod
    def _id(created_by_ref, request_id=None):
        if request_id is None:
            return "wi_%s" % uuid.uuid4().hex
        try:
            request = uuid.UUID(str(request_id))
        except (ValueError, TypeError, AttributeError) as error:
            raise WorkItemValidationError("request_id must be a UUID") from error
        derived = uuid.uuid5(uuid.NAMESPACE_URL, "%s\0%s" % (created_by_ref, request))
        return "wi_%s" % derived.hex

    def _validate(self, manifest):
        errors = self.contract.validation_errors(manifest, **self.authority_provider())
        if errors:
            raise WorkItemValidationError("; ".join(errors))

    @staticmethod
    def _same_request(existing, candidate):
        fields = (
            "project_ref", "title", "objective", "goal_refs", "success_criteria",
            "constraints", "ask", "labels", "context", "execution_policy", "created_by_ref",
        )
        return all(existing.get(field) == candidate.get(field) for field in fields)

    def compile(self, draft, created_by_ref, request_id=None):
        draft = copy.deepcopy(draft or {})
        unknown = sorted(set(draft) - CREATE_FIELDS)
        if unknown:
            raise WorkItemValidationError("unknown WorkItem fields: %s" % unknown)
        # `autonomy` 与 goal_refs/constraints/execution_policy 同列**可省**:
        # 档位是"这件活你全包吗"的业务意图,建的时候多数人还没想过 —— 逼填只会逼出假值。
        # `ask` 与它们同列**可省**:没跑 `/ask` 直接 `/do` 是合法路径(ADR 0095 §5),
        # 逼填只会逼出一句复述标题的假原话 —— 那比没有更糟,因为它看起来像锚。
        required = CREATE_FIELDS - {"goal_refs", "constraints", "execution_policy",
                                    "autonomy", "ask"}
        missing = sorted(field for field in required if field not in draft)
        if missing:
            raise WorkItemValidationError("missing WorkItem fields: %s" % missing)
        workitem_id = self._id(created_by_ref, request_id)
        project_ref = draft.get("project_ref")
        project_slug = str(project_ref or "").replace("project://", "", 1)
        policy = copy.deepcopy(draft.get("execution_policy") or {})
        policy.setdefault("coordinator_role_ref", None)
        policy.setdefault("required_role_refs", [])
        policy.setdefault("allowed_role_refs", [])
        policy.setdefault("preferred_hand_refs", [])
        policy.setdefault("allowed_hand_refs", [])
        policy.setdefault("workflow_ref", None)
        authorities = self.authority_provider()
        # ★ 一个 WorkItem 一块板(ADR 0087 修订)。板名就是 WorkItem id ——
        #   `wi_<32 hex>` 天然满足 `kanbanBoardRef` 的 pattern,schema 一个字都不用改。
        #   板**不需要显式创建**:`bind_root()` 里第一次 `kanban().create(board=...)`
        #   会经 `connect()` 自动 provision。
        #   ⚠️ 存量 WorkItem 仍带着项目板(Hermes 无跨板搬卡原语),两种归属都合法,
        #      判据见 `workitem/api.py` 的板归属校验。
        board_ref = "kanban://%s" % workitem_id
        now = self.clock()
        manifest = {
            "schema_version": 1,
            "id": workitem_id,
            "project_ref": project_ref,
            "title": draft.get("title"),
            "objective": draft.get("objective"),
            "goal_refs": list(draft.get("goal_refs") or []),
            "success_criteria": list(draft.get("success_criteria") or []),
            "constraints": list(draft.get("constraints") or []),
            # 编译前端产物(ADR 0095)。缺省是 None 而不是 {} —— "没跑过 /ask" 与
            # "跑了但什么都没抽出来" 是两回事,别把前者压成后者。
            "ask": copy.deepcopy(draft.get("ask")) if draft.get("ask") else None,
            # 台账恒从空开始:它记的是**卡做完之后**发生的事,建的时候一条都不该有。
            "ledger": [],
            "labels": copy.deepcopy(draft.get("labels")),
            # 共享 Context 单元。`work://` 是**身份**,恒定不变。
            #
            # ★ storage-convergence M3:位置三字段(`origin_hand_ref`/`locations`/`shared_at`
            #   /`shared_revision`)已删除。ADR 0096 建它们的前提是「位置是状态」——
            #   而 Memory 中心化之后**位置是常量**(只有一个:中心空间),那套复杂度
            #   连同 `sharing_required()`/`staleness()`/`oc-work-bus` 一起失去存在理由。
            #   身份那一半(`work://` 恒定、机器不进 ref)**保留**,它仍然成立。
            "context": {
                "root_ref": "work://%s/%s-%s" % (
                    project_slug, workitem_id, title_slug(draft.get("title"))),
                "revision": None,
            },
            "execution_policy": policy,
            "runtime": {
                "board_ref": board_ref,
                "root_card_ref": None,
                "binding_state": "pending",
                "last_error": None,
            },
            "artifact_index_ref": None,
            "status": "active",
            "created_by_ref": created_by_ref,
            # 规划者(ADR 0089)= 谁把这件活编译成 Card DAG。建的时候**还没人拆**,故恒为 null;
            # 由 `record_planner()` 在落卡成功后写。它与 `created_by_ref` 是两根不同的轴 ——
            # owner 是租户不变式,planner 是能力绑定,合并了就没法表达「A 帮 B 拆 B 的活」。
            "planner_ref": None,
            # 自治档位(使用分层 W3)。词汇复用 ADR 0048 的 Mode A/B,不造新词。
            # 建的时候不知道能不能自治(assignee 是 plan 时才定的),故默认 None = 未声明。
            "autonomy": draft.get("autonomy"),
            "created_at": now,
            "updated_at": now,
            "revision": 1,
        }
        self._validate(manifest)
        return manifest

    def create(self, draft, created_by_ref="principal://founder", request_id=None):
        manifest = self.compile(draft, created_by_ref, request_id)
        ref = self.contract.workitem_ref(manifest["project_ref"], manifest["id"])
        try:
            return {"workitem": self.store.create(manifest), "deduped": False}
        except WorkItemConflict:
            existing = self.store.get(ref)
            if request_id is not None and self._same_request(existing, manifest):
                return {"workitem": existing, "deduped": True}
            raise

    def get(self, workitem_ref):
        return self.store.get(workitem_ref)

    def list(self, project_ref=None):
        if project_ref is not None and project_ref not in self.authority_provider()["project_refs"]:
            raise WorkItemValidationError("unknown project_ref")
        return self.store.list(project_ref)

    def update(self, workitem_ref, patch, expected_revision):
        patch = copy.deepcopy(patch or {})
        unknown = sorted(set(patch) - UPDATE_FIELDS)
        if unknown:
            raise WorkItemValidationError("fields are not business-editable: %s" % unknown)
        current = self.store.get(workitem_ref)
        if current.get("status") != "active":
            raise WorkItemConflict("terminal WorkItem is immutable")
        candidate = copy.deepcopy(current)
        candidate.update(patch)
        candidate["revision"] = expected_revision + 1
        candidate["updated_at"] = self.clock()
        self._validate(candidate)
        return self.store.replace(workitem_ref, candidate, expected_revision)

    def record_planner(self, workitem_ref, planner_ref):
        """记下**谁把这件活拆成了 Card DAG**(ADR 0089 ③)。

        为什么不是 `update()` 的一个字段:`update()` 收的是**业务可编辑**字段
        (范围/验收/策略),而规划者是**溯源**,由落卡路径写、不由人 patch。
        故 `planner_ref` 刻意不在 `UPDATE_FIELDS` 里 —— 想改它只能再拆一次。

        为什么不是 identity:`workitem_store.IDENTITY_FIELDS` 是**冻结集**,进去的字段
        `replace()` 一律拒改。规划者可变(重拆就换人),所以它必须留在外面。
        同理它**不复用 `created_by_ref`**:owner 是租户不变式(恰好一个、永不共享),
        planner 是能力绑定;合并了就无法表达「A 帮 B 拆 B 的活」。

        幂等:已经是这个规划者就直接返回,不白涨一个 revision(重试/重复落卡是常态)。
        终态 WorkItem 不再接受任何写 —— 与 `update()` 同一条纪律。
        """
        manifest = self.store.get(workitem_ref)
        if manifest.get("planner_ref") == planner_ref:
            return manifest
        if manifest.get("status") != "active":
            raise WorkItemConflict("terminal WorkItem is immutable")
        candidate = copy.deepcopy(manifest)
        candidate["planner_ref"] = planner_ref
        candidate["revision"] = manifest["revision"] + 1
        candidate["updated_at"] = self.clock()
        self._validate(candidate)
        return self.store.replace(workitem_ref, candidate, manifest["revision"])

    # ── 关注点台账(ADR 0095)────────────────────────────────────────────────
    # 台账回答的问题不是"agent 做了什么",是"**你当初在意的那几条,现在各自怎样了**"。
    # 这个方向的翻转就是它存在的全部理由:链路上其余每一份摘要的接收者都是 agent
    # (`work_signal.result` 给 bridge · Hermes `handoff_summary` 给下一张卡的 worker ·
    #  board-feedback 给模型的下一轮 prompt),**没有一份是写给人的**。
    #
    # 四态是**闭集**,与座舱放行四动作同纪律 —— 人读第二次就不必再读格式,
    # 全部认知带宽留给内容。
    _LEDGER_ENTRY_FIELDS = MODEL.LEDGER_ENTRY_FIELDS
    # 幂等键:重跑 `/result` 是常态(卡改了再看一次、换个会话再问一次),
    # 同一条判定不该在台账里出现两遍、更不该白涨 revision。
    _LEDGER_IDENTITY = MODEL.LEDGER_IDENTITY

    @classmethod
    def _ledger_key(cls, entry):
        return MODEL.ledger_key(entry)

    def _writable(self, workitem_ref):
        manifest = self.store.get(workitem_ref)
        if manifest.get("status") != "active":
            raise WorkItemConflict("terminal WorkItem is immutable")
        return manifest

    def append_ledger(self, workitem_ref, entries, expected_revision, card_ref=None):
        """追加台账条目 —— **只追加,不改既有条目**。

        台账是历史不是当前状态视图:同一条关注点可以先 `shifted` 后 `broken`,两条都要留着,
        因为"它是怎么一步步变坏的"正是人补上理解的那部分。读侧要"当前怎样"就取
        `concern_table()`(按 `at` 取每个 ref 的末条),而不是让写侧去覆盖。

        `at` 由**服务端时钟**填,不信调用方 —— 它是排序键,让调用方给等于让它改历史顺序。
        `acked` 恒从 False 开始:一条判定不能自称"人已经看过了"。
        """
        if not isinstance(entries, list) or not entries:
            raise WorkItemValidationError("entries 必须是非空数组")
        manifest = self._writable(workitem_ref)
        existing = list(manifest.get("ledger") or [])
        seen = {self._ledger_key(entry) for entry in existing}
        now = self.clock()
        fresh = []
        for entry in entries:
            if not isinstance(entry, dict):
                raise WorkItemValidationError("每条台账条目必须是对象")
            unknown = sorted(set(entry) - self._LEDGER_ENTRY_FIELDS)
            if unknown:
                raise WorkItemValidationError("台账条目含未知字段: %s" % unknown)
            # 构造式白名单:只 pick 显式字段,与 dumper/profile_ask 同一条纪律。
            row = {
                "ref": entry.get("ref"),
                "verdict": entry.get("verdict"),
                "one_line": entry.get("one_line"),
                "evidence_ref": entry.get("evidence_ref"),
                "card_ref": entry.get("card_ref") or card_ref,
                "acked": False,
                "at": now,
            }
            key = self._ledger_key(row)
            if key in seen:
                continue
            seen.add(key)
            fresh.append(row)
        if not fresh:
            return manifest
        candidate = copy.deepcopy(manifest)
        candidate["ledger"] = existing + fresh
        candidate["revision"] = expected_revision + 1
        candidate["updated_at"] = now
        # 先校验再落盘 —— 非法 `ref`(指向不存在的关注点)必须在**磁盘被改之前**弹回,
        # 否则一条孤儿条目会把整件 WorkItem 变成 store.get() 读不出来的 corrupt。
        self._validate(candidate)
        return self.store.replace(workitem_ref, candidate, expected_revision)

    def ack_ledger(self, workitem_ref, indexes, expected_revision):
        """把若干 `broken` 条目标记为人已处理(`/next` 第 5 类的收尾动作)。

        只允许 `broken`:其余三档本来就不打断人,ack 它们没有意义 —— 而**静默跳过**
        比报错更糟(人会以为自己 ack 掉了一条 broken,实际那条还在队列里)。
        """
        if not isinstance(indexes, list) or not indexes:
            raise WorkItemValidationError("ack 必须是非空的下标数组")
        manifest = self._writable(workitem_ref)
        ledger = copy.deepcopy(manifest.get("ledger") or [])
        changed = False
        for index in indexes:
            if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(ledger):
                raise WorkItemValidationError("台账下标越界: %r(共 %d 条)" % (index, len(ledger)))
            if ledger[index].get("verdict") != "broken":
                raise WorkItemValidationError(
                    "只有 broken 条目需要 ack;第 %d 条是 %s" % (index, ledger[index].get("verdict")))
            if not ledger[index].get("acked"):
                ledger[index]["acked"] = True
                changed = True
        if not changed:
            return manifest
        candidate = copy.deepcopy(manifest)
        candidate["ledger"] = ledger
        candidate["revision"] = expected_revision + 1
        candidate["updated_at"] = self.clock()
        self._validate(candidate)
        return self.store.replace(workitem_ref, candidate, expected_revision)

    @staticmethod
    def open_concerns(manifest):
        """未 ack 的 `broken` —— `/next` 的第 5 类注意力。

        它与现有四类的区别是**它不要你动手,它要你改主意**:一条你当初写下的判断被现实
        推翻了。这是「问错了问题」在执行期唯一的现形机会,所以它必须打断人。
        """
        return MODEL.open_concerns(manifest)

    # 关注点的四个来源 → `ref` 前缀。顺序即展示顺序(人先看判据,再看约束,最后看自己的前提)。
    CONCERN_SOURCES = MODEL.CONCERN_SOURCES

    @classmethod
    def concern_table(cls, manifest):
        """关注点 × 最新判定 —— `/result` 渲染的那张表。

        **派生、不存储**(与 `execution()`/`context_state()` 同构)。每个 `ref` 取按 `at` 排序的
        **末条**作为"现在怎样",完整历史仍在 `ledger` 里 —— 表是视图,台账是真相。
        """
        return MODEL.concern_table(manifest)

    def abandon_plan(self, workitem_ref, reason, actor="workitem-runtime"):
        """**重新声明现状**:把这件活剩下没做的卡全部作废,并把 root 收敛为 done(非顺利路径 W2)。

        ## 它解决的真实场景

        用户**用别的方式把事情做完了**。他要的不是"逐张取消这 5 张卡",而是
        「这件 WorkItem 已经达成,剩下的卡不用做了」。那是一个 **WorkItem 级动作**,
        不是 5 次卡级操作 —— 这正是 Kubernetes 的答案:你不 undo,你**改期望状态**,系统收敛。

        ## 为什么 root 要收敛成 done,而不是一起 archive

        `cancel_subgraph(root)` 会把 root 自己也归档。而 `accept()` 的四道前置里有一条是
        **root Card 必须 done** —— root 一旦 archived,这件活就**再也验收不了**,
        用户会卡在一个自己造的死角里。那正是本轮判据("别把用户锁在自己造的错误里")要避免的。

        所以:**后代作废 + root 完成**。做完之后 `workitem_accept` 可以正常盖章。

        ## 与 `workitem_cancel` 的区别(别混)

        · `abandon_plan` —— 「这件事**达成了**,剩下的卡不做了」→ WorkItem 仍 active、可验收;
        · `workitem_cancel` —— 「这件事**不做了**」→ WorkItem 进终态,座舱专属。

        `reason` **必填** —— 覆写留痕的全部价值就在于三个月后看得懂;
        它落进 root 卡的 result,并留一条 Records 回执。
        """
        return OPS.abandon_plan(self, workitem_ref, reason, actor)

    @staticmethod
    def _card_parts(manifest):
        runtime = manifest.get("runtime") or {}
        root_ref = runtime.get("root_card_ref")
        if not root_ref or not root_ref.startswith(runtime.get("board_ref", "") + "/"):
            raise WorkItemValidationError("WorkItem has no valid root Card binding")
        return runtime["board_ref"][len("kanban://"):], root_ref.rsplit("/", 1)[1]

    def _root_body(self, manifest):
        policy = manifest.get("execution_policy") or {}
        lines = [
            "WorkItem: %s" % self.contract.workitem_ref(manifest["project_ref"], manifest["id"]),
            "Objective: %s" % manifest["objective"],
            "Context: %s" % manifest["context"]["root_ref"],
        ]
        criteria = manifest.get("success_criteria") or []
        constraints = manifest.get("constraints") or []
        if criteria:
            lines.append("\nSuccess criteria:\n" + "\n".join("- " + value for value in criteria))
        if constraints:
            lines.append("\nConstraints:\n" + "\n".join("- " + value for value in constraints))
        if policy.get("required_role_refs"):
            lines.append("\nRequired roles: " + ", ".join(policy["required_role_refs"]))
        if policy.get("allowed_role_refs"):
            lines.append("Allowed roles: " + ", ".join(policy["allowed_role_refs"]))
        if policy.get("allowed_hand_refs"):
            lines.append("Allowed hands: " + ", ".join(policy["allowed_hand_refs"]))
        return "\n".join(lines)

    def _replace_runtime(self, manifest, *, binding_state, root_card_ref=None, last_error=None):
        candidate = copy.deepcopy(manifest)
        candidate["runtime"] = dict(candidate["runtime"])
        candidate["runtime"].update({
            "root_card_ref": root_card_ref,
            "binding_state": binding_state,
            "last_error": last_error,
        })
        candidate["revision"] = manifest["revision"] + 1
        candidate["updated_at"] = self.clock()
        self._validate(candidate)
        ref = self.contract.workitem_ref(candidate["project_ref"], candidate["id"])
        try:
            return self.store.replace(ref, candidate, manifest["revision"])
        except WorkItemConflict:
            latest = self.store.get(ref)
            expected = latest.get("runtime") or {}
            if (expected.get("binding_state") == binding_state
                    and expected.get("root_card_ref") == root_card_ref
                    and expected.get("last_error") == last_error):
                return latest
            raise

    def bind_root(self, workitem_ref):
        manifest = self.store.get(workitem_ref)
        runtime = manifest["runtime"]
        if runtime["binding_state"] == "bound" and runtime.get("root_card_ref"):
            return manifest
        board = runtime["board_ref"][len("kanban://"):]
        marker = "oc-workitem:%s" % manifest["id"]
        try:
            found = self.kanban().find_by_created_by(marker, board=board, include_archived=True)
            cards = list(found.get("cards") or [])
            if len(cards) > 1:
                raise WorkItemError("multiple Hermes Cards share WorkItem marker")
            card = cards[0] if cards else None
            if card and card.get("status") == "archived":
                raise WorkItemError("existing WorkItem root Card is archived")
            if card is None:
                coordinator = (manifest.get("execution_policy") or {}).get("coordinator_role_ref")
                assignee = coordinator[len("agent://"):] if coordinator else None
                created = self.kanban().create(
                    manifest["title"], assignee=assignee, body=self._root_body(manifest),
                    board=board, created_by=marker, idempotency_key=marker, triage=True)
                if created.get("error") or created.get("id") is None:
                    raise WorkItemError(created.get("error") or "Hermes create returned no Card id")
                card = {"id": created["id"], "status": "triage"}
            root_ref = "kanban://%s/%s" % (board, card["id"])
            return self._replace_runtime(
                manifest, binding_state="bound", root_card_ref=root_ref, last_error=None)
        except Exception as error:  # noqa: BLE001 -- durable failed state is the saga recovery point
            detail = "%s: %s" % (type(error).__name__, str(error)[:440])
            try:
                self._replace_runtime(
                    manifest, binding_state="failed", root_card_ref=None, last_error=detail)
            except WorkItemConflict:
                pass
            raise

    def create_with_root(self, draft, created_by_ref="principal://founder", request_id=None):
        return OPS.open_with_root(self, draft, created_by_ref, request_id)

    def _ensure_context_unit(self, manifest, created_by_ref):
        """建 Context 单元的目录骨架。**中心化之后这是脑的活。**

        ## 为什么这一步以前不存在,以及它缺席的代价

        ADR 0096 时代单元住**手侧**,而大脑对手的工作区是 `/workspace:ro` 只读挂载 ——
        所以那时 `context_state()` 明确"只检测不创建",创建交给手侧
        `create-workitem-context.py`。

        **但没有人跑它。** 2026-08-08 核心机实测:`hermes-home/memory` 与 `~/.oc/work`
        下的 `wi_*` 目录数**都是 0** —— ADR 0096 落地两天,一个单元都没物化出来。
        这也解释了 0096 §6 自陈的"收割还没跑过一次真实关单":收割的对象根本不存在。

        ADR 0098 把单元搬进**中心 Memory 空间**,脑对它是 RW —— 那条"只读所以不能建"
        的理由随之消失。于是建单元回到它本来该在的地方:**谁建 WorkItem,谁建它的 Context**。

        ## 失败不阻断创建

        单元建不出来(磁盘满 / 权限)时**只记 warning,不回滚 WorkItem** ——
        WorkItem 已经在 `oc.db` 里落定了,为了一个可重建的目录骨架去撤销一次业务创建,
        代价与收益完全不成比例。缺失是**可见**的:`context_state()` 会报 `materialized: false`。
        """
        root_ref = str((manifest.get("context") or {}).get("root_ref") or "")
        if not root_ref.startswith("work://"):
            return None                       # 存量 repo:// 形态:它住项目 repo,不归这里建
        try:
            parse_work_ref = _PORTS.get("memory_parse_work_ref")
            create_unit = _PORTS.get("memory_create_unit")
            if parse_work_ref is None or create_unit is None:
                return None
            parsed = parse_work_ref(root_ref)
            if parsed is None:
                return None
            project, unit, _ = parsed
            owner = str(created_by_ref or "").split("://")[-1]
            return create_unit(project, unit, owner)
        except Exception as error:            # noqa: BLE001 —— 见 docstring「失败不阻断创建」
            self._log_warning("Context 单元未能物化(%s: %s);WorkItem 已创建,"
                              "context_state 会报 materialized:false"
                              % (type(error).__name__, error))
            return None

    @staticmethod
    def _log_warning(message):
        import sys
        print("[workitem] WARN %s" % message, file=sys.stderr, flush=True)

    def execution(self, workitem_ref):
        manifest = self.store.get(workitem_ref)
        if manifest["runtime"]["binding_state"] != "bound":
            return {"known": False, "reason": manifest["runtime"]["binding_state"]}
        board, card_id = self._card_parts(manifest)
        graph = self.kanban().subgraph(card_id, board=board)
        if graph.get("error"):
            return {"known": False, "reason": graph["error"]}
        counts = {}
        roles = set()
        for card in graph.get("cards") or []:
            counts[card["status"]] = counts.get(card["status"], 0) + 1
            if card.get("assignee"):
                roles.add("agent://%s" % card["assignee"])
        return {
            "known": True,
            "total": len(graph.get("cards") or []),
            "counts": counts,
            "role_refs": sorted(roles),
            "truncated": bool(graph.get("truncated")),
        }

    def context_state(self, manifest):
        """派生读模型:共享 Context 目录**物化了没有**(ADR 0085 ③/④)。

        为什么只检测不创建 —— 这不是偷懒,是部署拓扑决定的:
        `docker-compose.yml` 把手的工作区以 **`/workspace:ro`** 挂进 brain-mcp。
        **大脑对项目 repo 只读**,物化只能发生在有写权的一侧(手,经
        `context/workitem/materialize/create-context.py`)。把挂载改成 RW 会让大脑
        能改任何项目的代码 —— 为了少跑一个脚本换这个,不划算。

        所以本方法做的是让缺口**可见**:`context.root_ref` 此前从未被任何代码解引用,
        于是「共享 Context」是否真的存在,系统自己不知道。现在它知道了。

        派生、不存储、不回写 manifest —— 与 `execution()` 同构(承载不回写五域)。
        「该有哪些文档」来自 Context derived view 的 `dir`(ADR 0085 ⑨ 修正后才可用:
        此前它零读者且工作面三条全部错一级)。
        """
        ref = ((manifest.get("context") or {}).get("root_ref") or "")
        state = {"root_ref": ref, "materialized": False, "present": [], "missing": []}
        unit = None
        if ref.startswith("work://"):
            # storage-convergence M3:中心 Memory 空间。**位置是常量** —— 不再有
            # 「本机有没有那份」这个问题,也就不再需要 `staleness()`/`locations` 来回答它。
            # 解析收口在 `memory_space`(全 OC 唯一知道该空间物理布局的地方)。
            resolve = _PORTS.get("memory_resolve")
            if resolve is None:
                state["reason"] = "Memory resolver 未注入"
                return state
            unit = resolve(ref)
            if unit is None:
                state["reason"] = "context.root_ref 不是合法的 work:// 单元引用"
                return state
        elif ref.startswith("repo://"):
            slug, _, relative = ref[len("repo://"):].partition("/")
            record = (_PORTS.get("project_read") or _default_project_read)(slug) or {}
            root = record.get("local_workdir")
            if not root or not relative:
                state["reason"] = "项目 %s 在本机无 local_workdir(跨机时属正常)" % slug
                return state
            unit = os.path.join(root, *relative.split("/"))
        else:
            state["reason"] = "context.root_ref 不是 work:// 或 repo:// 引用"
            return state
        # 解析出来的单元路径**只算这一次**,并带回给调用方(`harvest_summary` 复用它)——
        # 两处各解一遍 root_ref,就会在 work:// 这种迁移时刻分头漂。
        state["unit"] = unit
        if not os.path.isdir(unit):
            state["reason"] = "共享 Context 目录尚未物化(由手侧 create-workitem-context.py 建)"
            return state
        for name, path in self._expected_documents(unit):
            (state["present"] if os.path.isfile(path) else state["missing"]).append(name)
        state["materialized"] = not state["missing"]
        return state

    @staticmethod
    def _expected_documents(unit):
        """工作面文种 → 该单元内的期望落点。

        真相源是 `carriers[]` 的 `dir`,不在此硬编码 ——
        这正是 ADR 0085 ⑨ 修正 `dir` 之后才可能做的事(此前它零读者,且工作面三条全部错一级)。
        ★2026-08-08:直读 `carriers()`,不再经已退役的 `entries()` 兼容视图。
          筛选条件 `tier == 1 且有 schema` 精确等价于旧的 `plane == "work"`
          ——「有 schema ⟺ 它是一个文种」是判别式本身,不需要 `form` 这个派生字段。
        只把**开工与关单必备**的三份算作缺失:spec(要做什么)· plan(怎么做)·
        acceptance(做完的标准);qa/review/handoff 报告按需产出,不算缺。
        """
        required = {"spec": "spec.md", "plan": "plan.md"}
        try:
            entries = _repo.context_api().carriers()
        except Exception:      # noqa: BLE001 —— 取不到声明视图 = 检测不了,不假装「没缺」
            return ()
        out = {}
        for entry in entries:
            if entry.get("tier") != 1 or not entry.get("schema"):
                continue
            for declared in entry.get("dir") or []:
                _, _, tail = declared.partition("<unit>/")
                if not tail:
                    continue
                filename = required.get(entry.get("id"))
                if filename:
                    out[filename] = os.path.join(unit, *tail.split("/"), filename)
                elif entry.get("id") == "report" and tail.rstrip("/").endswith("context"):
                    # acceptance 是 doc:report + report_kind:acceptance,住 context/(ADR 0085 ⑨)
                    out["acceptance.md"] = os.path.join(unit, *tail.split("/"), "acceptance.md")
        return tuple(out.items())

    # 关单汇总的去向闭集 —— ★M6:从 Context derived view 派生,不再硬编码。
    # 此前 schema / validate-adr.py / 本处三份拷贝,漏改一处就静默漂移(实际发生过)。
    # 取不到声明视图就让 brain 起不来 —— 与读门 fail-loud 同纪律,不静默降级成旧值。
    HARVEST_DESTINATIONS = _repo.context_api().harvest_destinations()
    # 「留长期」= 出了这个 WorkItem 还活着的那几个去向;todo 是活的待办,none 是明确不留。
    LONG_TERM = _repo.context_api().long_term_destinations()

    def harvest_summary(self, manifest):
        """关单汇总(ADR 0085 ④):这单产生了什么 + 哪些留长期。

        **是汇总,不是门。** 永不拦 `accept` —— ADR 0062 的立场是判断权在人;
        硬门会逼 agent 替人判断,还会逼出敷衍的 `none`。这里只把清单摆出来。

        派生、不存储:真相在各工作面文档自己的 `harvest` frontmatter 里(P1 已把它的
        去向变成闭集,此前只查数组存在、词表形同虚设)。本方法只是把它们收拢分组。
        """
        return OPS.harvest_summary(self, manifest)

    @staticmethod
    def _frontmatter(path):
        try:
            with open(path, encoding="utf-8") as stream:
                text = stream.read()
        except (OSError, UnicodeError):
            return None
        if not text.startswith("---"):
            return None
        _, _, rest = text.partition("---")
        block, marker, _ = rest.partition("\n---")
        if not marker:
            return None
        try:
            document = yaml.safe_load(block)
        except yaml.YAMLError:
            return None
        return document if isinstance(document, dict) else None

    def view(self, workitem_ref):
        manifest = self.store.get(workitem_ref)
        return {"workitem": manifest,
                "execution": self.execution(workitem_ref),
                "context": self.context_state(manifest),
                # 关注点 × 最新判定(ADR 0095)。带进 view 是因为 `/result` 与 `/next` 都要它,
                # 而它是纯派生 —— 不带就逼每个调用方各自展平一遍 ledger,那才是抄第二遍。
                "concerns": self.concern_table(manifest)}

    def cancel(self, workitem_ref, expected_revision, actor="workitem-runtime"):
        return OPS.cancel(self, workitem_ref, expected_revision, actor)

    def _load_artifact_index(self, artifact_index_ref):
        """读 Artifact Index。**两种形态**:`work://`(中心 Memory 空间,现行)与
        `repo://`(存量,项目 repo 内)。

        ★ storage-convergence M2b:此前只认 `repo://`,而单元已被 ADR 0096 搬出项目 repo,
        且没有任何脚本会生成它 —— 于是 `accepted` 这条路走不完。两种都认,存量不迁也能关单。
        """
        if not isinstance(artifact_index_ref, str):
            raise WorkItemValidationError("artifact_index_ref must be a string")
        if artifact_index_ref.startswith("work://"):
            resolve = _PORTS.get("memory_resolve")
            if resolve is None:
                raise WorkItemValidationError("Memory resolver unavailable")
            path = resolve(artifact_index_ref)
            if path is None:
                raise WorkItemValidationError("invalid artifact_index_ref")
            try:
                with open(path, encoding="utf-8") as stream:
                    return yaml.safe_load(stream) or {}
            except (OSError, yaml.YAMLError) as error:
                raise WorkItemValidationError("Artifact Index unreadable: %s" % error) from error
        if not artifact_index_ref.startswith("repo://"):
            raise WorkItemValidationError("artifact_index_ref must be work:// or repo://")
        parsed = artifact_index_ref[len("repo://"):].split("/", 1)
        if len(parsed) != 2 or ".." in parsed[1].split("/"):
            raise WorkItemValidationError("invalid artifact_index_ref")
        project = (_PORTS.get("project_read") or _default_project_read)(parsed[0]) or {}
        root = project.get("local_workdir")
        if not root:
            raise WorkItemValidationError("Project workspace is unavailable")
        path = os.path.abspath(os.path.join(root, parsed[1]))
        base = os.path.abspath(root)
        if os.path.commonpath([base, path]) != base:
            raise WorkItemValidationError("artifact_index_ref escapes Project workspace")
        try:
            with open(path, encoding="utf-8") as stream:
                return yaml.safe_load(stream) or {}
        except (OSError, yaml.YAMLError) as error:
            raise WorkItemValidationError("Artifact Index unreadable: %s" % error) from error

    def accept(self, workitem_ref, artifact_index_ref, expected_revision,
               actor="workitem-runtime"):
        return OPS.accept(self, workitem_ref, artifact_index_ref, expected_revision, actor)
