"""WorkItem business service: draft compilation, authority checks, and CAS updates."""

import copy
import datetime
import glob
import os
import re
import uuid

import yaml

import _repo
import projects_registry as projects
from workitem_errors import WorkItemConflict, WorkItemError, WorkItemValidationError
from workitem_store import WorkItemStore


CREATE_FIELDS = frozenset((
    "title", "objective", "project_ref", "goal_refs", "success_criteria",
    "constraints", "labels", "execution_policy", "autonomy",
    # 编译前端产物(ADR 0095):人的原话 + 前提 + 反例。**可省** —— 没跑 `/ask` 就直接
    # `/do` 是合法路径,与 goal_refs 缺失同一条纪律(不阻塞,只是少一份锚)。
    "ask",
))
UPDATE_FIELDS = frozenset((
    "title", "objective", "goal_refs", "success_criteria", "constraints",
    "labels", "execution_policy",
    # 自治档位**可改**(使用分层 W3):它是业务意图("这件活你全包"),不是溯源。
    # 与 planner_ref 的区别就在这里 —— 后者是"谁拆的",改它等于篡改历史。
    "autonomy",
    # `ask` 可改:前提/反例是**事后想起来也该补**的东西 —— 一件活跑到一半才意识到
    # "原来我一直默认了 X",那条前提必须能加进去,否则 `/result` 永远汇报不到它。
    # ⚠️ `ledger` 刻意**不在**这里:它是运行期报告,只能经 `append_ledger`/`ack_ledger` 写。
    #    放进 patch 面 = 允许一次 patch 覆盖整段历史,与 planner_ref 同一条判据。
    "ask",
))
_SLUG_PART = re.compile(r"[^a-z0-9]+")


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def title_slug(value):
    slug = _SLUG_PART.sub("-", str(value or "").lower()).strip("-")
    return (slug[:48].strip("-") or "workitem")


def work_root():
    """手侧 Context 之家(ADR 0096)。`OC_WORK_ROOT` 覆盖,默认 `~/.oc/work`。

    ⚠️ 这是**手侧第一份原生真相** —— 此前手侧全是可弃物化产物(`.oc/project.json` 自己写着
    「丢了重跑 apply.py」)。不跨机的单元只存在于一台机上,那台机没了就没了。
    这是 ADR 0096 明知接受的代价,不是遗漏。
    """
    override = os.environ.get("OC_WORK_ROOT")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    return os.path.join(os.path.expanduser("~"), ".oc", "work")


def current_hand_ref():
    """这只手是谁(ADR 0096)。取不到就 None —— **绝不猜**。

    猜错的后果不是"标签写歪了":`context.locations` 是跨机时"去哪找这份上下文"的唯一线索,
    一个猜出来的 hand 会把人指到一台根本没有它的机器上。宁可空着(空 = 不知道,可见),
    也不要一个自信的错答案。
    """
    value = str(os.environ.get("OC_HAND_REF") or os.environ.get("OC_HAND") or "").strip()
    if not value:
        return None
    return value if value.startswith("hand://") else "hand://%s" % value


def machine_of(hand_ref, hands=None):
    """`hand://x` → `machine://y`,查 `infra/core/hands.yaml`。

    机器**永不与 hand 一起存第二份** —— 存两份就会漂,而漂了没人会发现。
    """
    if not hand_ref:
        return None
    try:
        rows = hands if hands is not None else _repo.infra_api().hands()
    except Exception:  # noqa: BLE001 —— 取不到声明层 = 算不出,不假装算得出
        return None
    for hand in rows or []:
        if "hand://%s" % hand.get("name") == hand_ref:
            return hand.get("machine_ref")
    return None


def sharing_required(manifest, hands=None):
    """这件活要不要把 Context 推上总线(ADR 0096 §4)。

    判据是**算出来的,不是判断题**:

        需要推 ⟺ execution_policy 涉及的 hand 跨了 >1 个 machine_ref

    `preferred_hand_refs` / `allowed_hand_refs` 已经在 manifest 里,`hands.yaml` 给出每只手的
    机器 —— 拆完图那一刻就算得出来。不跨机则**一个字节都不出本地**,这让绝大多数活零同步成本
    (现役四只手里 `hermes-core` 与 `cc-core` 同在 `core-host`)。

    返回 `{"required", "machines", "hands", "reason"}`;`hands.yaml` 取不到时 `required=None`
    (= 算不出,由调用方决定怎么处置),**不是 False** —— 把"不知道"压成"不用推"会让跨机
    协作静默丢上下文。
    """
    policy = manifest.get("execution_policy") or {}
    involved = sorted({ref for key in ("preferred_hand_refs", "allowed_hand_refs")
                       for ref in (policy.get(key) or [])})
    origin = (manifest.get("context") or {}).get("origin_hand_ref")
    if origin:
        involved = sorted(set(involved) | {origin})
    if not involved:
        return {"required": False, "machines": [], "hands": [],
                "reason": "execution_policy 没有指定任何 hand —— 无从判断跨机,按不跨机处理"}
    try:
        rows = hands if hands is not None else _repo.infra_api().hands()
    except Exception as error:  # noqa: BLE001
        return {"required": None, "machines": [], "hands": involved,
                "reason": "读不到 infra/core/hands.yaml(%s)—— 算不出跨不跨机"
                          % type(error).__name__}
    machines, unknown = set(), []
    for hand_ref in involved:
        machine = machine_of(hand_ref, rows)
        (machines.add(machine) if machine else unknown.append(hand_ref))
    if unknown:
        # 一只不在册的手 = 机器未知 = 可能跨机。**不装作知道**。
        return {"required": None, "machines": sorted(machines), "hands": involved,
                "reason": "hand 不在 infra 声明里,机器未知:%s" % unknown}
    return {
        "required": len(machines) > 1,
        "machines": sorted(machines),
        "hands": involved,
        "reason": ("涉及 %d 台机器,必须推总线" % len(machines)) if len(machines) > 1
                  else "全部在 %s 上,留本地即可" % (sorted(machines)[0] if machines else "同一台机"),
    }


def live_authorities():
    project_api = _repo.project_api()
    goal_api = _repo.goal_api()
    team_api = _repo.team_api()
    infra_api = _repo.infra_api()
    projects = project_api.projects()
    roster = team_api.roster()
    workflow_refs = set()
    for path in glob.glob(os.path.join(_repo.REPO, "workflows", "*.yaml")):
        document = yaml.safe_load(open(path, encoding="utf-8")) or {}
        name = document.get("name") or os.path.splitext(os.path.basename(path))[0]
        workflow_refs.add("workflow://%s" % name)
    return {
        "project_refs": project_api.project_refs(),
        "goal_refs": goal_api.goal_refs(),
        "role_refs": {"agent://%s" % role["name"] for role in roster.get("roles", [])
                      if role.get("name")},
        "hand_refs": infra_api.hand_refs(),
        "workflow_refs": workflow_refs,
        "board_refs_by_project": {
            "project://%s" % item["slug"]: "kanban://%s" % (item.get("board") or item["slug"])
            for item in projects
        },
    }


def resolve_plan_target(project_board, workitem_ref=None, goal=None, workitem=None,
                        service=None, created_by_ref=None):
    """`/work plan` 的落点解析(使用分层 W2):**上板必有 WorkItem**。

    返回 `{"workitem_ref", "board", "root_id", "created", "placeholder"}` 或 `{"error": …}`。

    ## 规则

        不上板 → 什么都不建,直接干(**那就别调 team_commit**)
        上板   → 必有 WorkItem
        中间不存在第三态

    改造前 `/work plan <裸目标>` 直接往项目板落卡,**不要求 WorkItem 存在**。后果是
    **游离卡在业务层不可见**:`workitem_list` 查不到它们,业务视图静默少报正在进行的活。

    ## 三条路径

    ① `workitem_ref` 给了 → 用它(必须 active + root 已绑定)。
    ② 没给 → 用 `goal` **自动建一件**(`create_with_root` 自带 request_id 幂等)。
    ③ `workitem` 给了完整草案 → 按草案建,不用占位值。

    ## ② 为什么允许占位值

    schema 要求 `success_criteria` 至少一条、`labels` 八个维度齐 —— 而一个裸 goal 字符串
    推不出这些。两种做法:
      · **拒绝**(逼调用方先建 WorkItem)—— 会打断所有存量调用方,且把成本转嫁给用户;
      · **建 + 占位 + 刺眼地说出来**(本实现)。

    选后者,因为**本轮要消灭的失败模式是"活看不见",不是"元数据不完美"**。
    带占位验收标准的 WorkItem 是**可见、可改**的;游离卡不是。
    响应里 `placeholder=True` + 一条 warning 明说要去补 —— 不静默。
    """
    svc = service or WorkItemService()
    contract = svc.contract
    if workitem_ref:
        try:
            manifest = svc.store.get(workitem_ref)
        except Exception as error:  # noqa: BLE001
            return {"error": "找不到这件 WorkItem:%s(%s)" % (workitem_ref, type(error).__name__)}
        if manifest.get("status") != "active":
            return {"error": "WorkItem 已是终态(%s),不能再往它下面拆卡。" % manifest.get("status"),
                    "workitem_ref": workitem_ref}
        runtime = manifest.get("runtime") or {}
        root_ref = runtime.get("root_card_ref")
        if runtime.get("binding_state") != "bound" or not root_ref:
            return {"error": "这件 WorkItem 的 root 卡还没绑定(binding_state=%s)——"
                             "它的执行图无处可挂。" % runtime.get("binding_state"),
                    "workitem_ref": workitem_ref}
        board = str(runtime.get("board_ref") or "")[len("kanban://"):]
        return {"workitem_ref": workitem_ref, "board": board,
                "root_id": root_ref.rsplit("/", 1)[1], "created": False, "placeholder": False}

    title = str((goal or "")).strip().splitlines()[0][:160] if (goal or "").strip() else ""
    draft = copy.deepcopy(workitem) if isinstance(workitem, dict) else None
    placeholder = draft is None
    if draft is None:
        if not title:
            return {"error": "要上板就必须有一件 WorkItem:给 `workitem_ref=<已有的活>`,"
                             "或给 `goal=<一句话目标>` 让我建一件。"
                             "(不想上板就别调本工具 —— 单人当场做完的活直接干最丝滑。)"}
        draft = {
            "title": title,
            "objective": str(goal or "").strip()[:8000],
            "success_criteria": ["(待补)本活的全部子卡完成并通过验收"],
            "goal_refs": [],
            "constraints": [],
            "labels": {"kind": "feature", "intent": "build", "source": "founder",
                       "impact": "medium", "urgency": "normal", "risk": "low",
                       "horizon": "this-cycle", "tags": []},
        }
    draft.setdefault("project_ref", "project://%s" % project_board)
    try:
        created = svc.create_with_root(draft, created_by_ref or "principal://founder")
    except Exception as error:  # noqa: BLE001
        return {"error": "自动建 WorkItem 失败:%s: %s" % (type(error).__name__, str(error)[:200])}
    manifest = created["workitem"]
    runtime = manifest.get("runtime") or {}
    root_ref = runtime.get("root_card_ref") or ""
    if not root_ref:
        return {"error": "WorkItem 建了但 root 卡没绑上 —— 执行图无处可挂,先修 binding。",
                "workitem_ref": contract.workitem_ref(manifest["project_ref"], manifest["id"])}
    return {
        "workitem_ref": contract.workitem_ref(manifest["project_ref"], manifest["id"]),
        "board": str(runtime.get("board_ref") or "")[len("kanban://"):],
        "root_id": root_ref.rsplit("/", 1)[1],
        "created": not created.get("deduped"),
        "placeholder": placeholder,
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
            import kanban_tools
            self._kanban = kanban_tools
        return self._kanban

    def _write_receipt(self, manifest, outcome, actor, evidence_refs):
        try:
            writer = self.receipt_writer
            if writer is None:
                import records_tools
                writer = records_tools.append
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
            # 共享 Context 单元(ADR 0096)。`work://` 是**身份**,恒定不变 —— 机器/手一律不进
            # 这个 ref,因为一个单元从「只在本地」变成「已推送」是最常发生的状态迁移,
            # 地址里若编了机器,这次迁移就会让所有引用它的地方一起失效。
            # 位置是**状态**,住在下面三个字段里。
            "context": {
                "root_ref": "work://%s/%s-%s" % (
                    project_slug, workitem_id, title_slug(draft.get("title"))),
                "revision": None,
                "origin_hand_ref": draft.get("origin_hand_ref") or current_hand_ref(),
                "locations": [],
                "shared_at": None,
                "shared_revision": None,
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
    _LEDGER_ENTRY_FIELDS = frozenset(("ref", "verdict", "one_line", "evidence_ref", "card_ref"))
    # 幂等键:重跑 `/result` 是常态(卡改了再看一次、换个会话再问一次),
    # 同一条判定不该在台账里出现两遍、更不该白涨 revision。
    _LEDGER_IDENTITY = ("ref", "verdict", "one_line", "card_ref")

    @classmethod
    def _ledger_key(cls, entry):
        return tuple(entry.get(name) for name in cls._LEDGER_IDENTITY)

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
        out = []
        for index, entry in enumerate(manifest.get("ledger") or []):
            if entry.get("verdict") == "broken" and not entry.get("acked"):
                out.append({"index": index, **{k: entry.get(k) for k in
                                               ("ref", "one_line", "evidence_ref", "card_ref", "at")}})
        return out

    # 关注点的四个来源 → `ref` 前缀。顺序即展示顺序(人先看判据,再看约束,最后看自己的前提)。
    CONCERN_SOURCES = (
        ("success", "success_criteria", None),
        ("constraint", "constraints", None),
        ("premise", "premises", "ask"),
        ("not_this", "not_this", "ask"),
    )

    @classmethod
    def concern_table(cls, manifest):
        """关注点 × 最新判定 —— `/result` 渲染的那张表。

        **派生、不存储**(与 `execution()`/`context_state()` 同构)。每个 `ref` 取按 `at` 排序的
        **末条**作为"现在怎样",完整历史仍在 `ledger` 里 —— 表是视图,台账是真相。
        """
        latest = {}
        appeared = []
        for entry in manifest.get("ledger") or []:
            ref = entry.get("ref")
            if ref == "new":
                appeared.append(entry)
                continue
            previous = latest.get(ref)
            if previous is None or str(entry.get("at") or "") >= str(previous.get("at") or ""):
                latest[ref] = entry
        rows = []
        for prefix, field, container in cls.CONCERN_SOURCES:
            holder = manifest.get(container) if container else manifest
            if not isinstance(holder, dict):
                continue
            for index, text in enumerate(holder.get(field) or []):
                ref = "%s:%d" % (prefix, index)
                entry = latest.get(ref)
                rows.append({
                    "ref": ref, "kind": prefix, "text": text,
                    "verdict": (entry or {}).get("verdict"),
                    "one_line": (entry or {}).get("one_line"),
                    "evidence_ref": (entry or {}).get("evidence_ref"),
                    "card_ref": (entry or {}).get("card_ref"),
                })
        return {
            "concerns": rows,
            # `new` 是 unknown unknowns 的**事后**捕获口 —— 事前列前提必然列漏,
            # 漏的那些会在这里浮上来。它没有锚,所以单列。
            "surfaced": appeared,
            "unanswered": [row["ref"] for row in rows if row["verdict"] is None],
            "open_broken": cls.open_concerns(manifest),
        }

    # ── 位置状态(ADR 0096)──────────────────────────────────────────────────
    # `root_ref` 是身份、恒定;这三个字段是状态、会变。分开的理由见 ADR §2:
    # 一个单元从「只在本地」变成「已推送」不能改变它的地址。

    def record_location(self, workitem_ref, hand_ref, expected_revision, present=True):
        """记下/撤销「这只手本地有这份 Context」。

        `locations` 是**复数**(git-annex 的 whereis 教训:单数就是单点失效)。
        机器不存 —— 由 `hand://` 查 `hands.yaml` 推导,存两份必漂。
        """
        if not str(hand_ref or "").startswith("hand://"):
            raise WorkItemValidationError("hand_ref 必须是 hand:// 引用")
        manifest = self._writable(workitem_ref)
        context = dict(manifest.get("context") or {})
        locations = list(context.get("locations") or [])
        if present and hand_ref not in locations:
            locations.append(hand_ref)
        elif not present and hand_ref in locations:
            locations.remove(hand_ref)
        else:
            return manifest                      # 幂等:已是目标状态就不白涨 revision
        context["locations"] = sorted(locations)
        return self._replace_context(manifest, context, expected_revision)

    def mark_shared(self, workitem_ref, expected_revision, hand_ref=None, at=None):
        """记下「这份 Context 已推上总线,钉在第几版」。

        ★ `shared_revision` 是**跨机陈旧检测唯一的抓手**:手 B 拉到的那份 spec 是手 A 在
        manifest 第 N 版时生成的;manifest 现在到了第 M 版。`M > N` = 那份上下文过期了。
        没有这个数,B 会照着旧判据干完一整轮,而**没有任何东西会报错**。
        所以 schema 把 `shared_at` 与 `shared_revision` 定成必须成对。
        """
        manifest = self._writable(workitem_ref)
        root_ref = str((manifest.get("context") or {}).get("root_ref") or "")
        if not root_ref.startswith("work://"):
            # 存量 `repo://` 单元住在项目 repo 里,本来就随项目 git 走,没有"推总线"这回事。
            raise WorkItemValidationError(
                "只有 work:// 单元能推总线;这件活的 Context 还是存量 repo:// 形态")
        context = dict(manifest.get("context") or {})
        context["shared_at"] = at or self.clock()
        # 钉的是**推的那一刻**的版本,不是 +1 后的版本 —— 陈旧比较的基准必须是内容对应的那一版。
        context["shared_revision"] = manifest["revision"]
        if hand_ref and hand_ref not in (context.get("locations") or []):
            context["locations"] = sorted(list(context.get("locations") or []) + [hand_ref])
        return self._replace_context(manifest, context, expected_revision)

    def _replace_context(self, manifest, context, expected_revision):
        if manifest["revision"] != expected_revision:
            raise WorkItemConflict("WorkItem revision changed")
        candidate = copy.deepcopy(manifest)
        candidate["context"] = context
        candidate["revision"] = expected_revision + 1
        candidate["updated_at"] = self.clock()
        self._validate(candidate)
        ref = self.contract.workitem_ref(candidate["project_ref"], candidate["id"])
        return self.store.replace(ref, candidate, expected_revision)

    def staleness(self, manifest):
        """总线上那份 Context 是不是已经过期(ADR 0096 §5 第 3 道检查)。

        **派生、不存储。** 跨机最危险的失败不是「找不到」,是「找到了但是旧的」。
        """
        context = manifest.get("context") or {}
        shared_revision = context.get("shared_revision")
        if not context.get("shared_at") or not shared_revision:
            return {"shared": False, "stale": False,
                    "reason": "没推上总线(不跨机时这是正确的稳态)"}
        current = manifest.get("revision")
        stale = bool(current and current > shared_revision)
        return {
            "shared": True, "stale": stale,
            "shared_revision": shared_revision, "current_revision": current,
            "reason": ("总线上那份钉在第 %s 版,WorkItem 已到第 %s 版 —— **上下文过期**,"
                       "重新生成并推一次" % (shared_revision, current)) if stale
                      else "总线上那份与 WorkItem 同版",
        }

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
        note = str(reason or "").strip()
        if not note:
            raise WorkItemValidationError(
                "reason 必填:作废剩余计划要留下为什么(三个月后只有它解释得了这件事)。")
        manifest = self.store.get(workitem_ref)
        if manifest.get("status") != "active":
            raise WorkItemConflict("terminal WorkItem is immutable")
        board, root_id = self._card_parts(manifest)
        graph = self.kanban().subgraph(root_id, board=board)
        if graph.get("error"):
            raise WorkItemError(graph["error"])
        kanban = self.kanban()
        archived, failed = [], []
        # 后代最深处优先作废;**root 不在此列**(下面单独 complete)。
        rest = [c for c in (graph.get("cards") or [])
                if c["id"] != root_id and c["status"] not in ("done", "archived")]
        for card in sorted(rest, key=lambda item: (item["depth"], str(item["id"])), reverse=True):
            outcome = kanban.cancel(card["id"], board=board)
            (failed if (isinstance(outcome, dict) and outcome.get("error")) else archived).append(card["id"])
        done = kanban.complete(root_id, "手工达成 / 计划作废:%s" % note[:400], board=board)
        receipt = self._write_receipt(manifest, "canceled", actor,
                                      ["kanban://%s/%s" % (board, root_id)])
        return {
            "workitem_ref": workitem_ref,
            "abandoned": archived,
            "failed": failed,
            "root_id": root_id,
            "root_completed": not (isinstance(done, dict) and done.get("error")),
            "reason": note,
            "receipt": receipt,
            "note": "剩余 %d 张卡已作废,root 已收敛为 done —— 这件活现在可以 `workitem_accept` 盖章。"
                    "作废是**退场态不是删除**,历史仍可查,但没有取消归档的回路。" % len(archived),
        }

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
        created = self.create(draft, created_by_ref, request_id)
        manifest = created["workitem"]
        ref = self.contract.workitem_ref(manifest["project_ref"], manifest["id"])
        return {"workitem": self.bind_root(ref), "deduped": created["deduped"]}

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
        `context/context-ops/create-workitem-context.py`)。把挂载改成 RW 会让大脑
        能改任何项目的代码 —— 为了少跑一个脚本换这个,不划算。

        所以本方法做的是让缺口**可见**:`context.root_ref` 此前从未被任何代码解引用,
        于是「共享 Context」是否真的存在,系统自己不知道。现在它知道了。

        派生、不存储、不回写 manifest —— 与 `execution()` 同构(承载不回写五域)。
        「该有哪些文档」来自 Context 注册表的 `dir`(ADR 0085 ⑨ 修正后才可用:
        此前它零读者且工作面三条全部错一级)。
        """
        ref = ((manifest.get("context") or {}).get("root_ref") or "")
        state = {"root_ref": ref, "materialized": False, "present": [], "missing": []}
        unit = None
        if ref.startswith("work://"):
            # ADR 0096:手侧之家。大脑经 `~/.oc/work:ro` 只读挂载看本机那份;
            # 跨机那些不在本机 —— 那不是故障,是「没推 / 不该推」的正常态,由 `staleness()`
            # 与 `context.locations` 回答"它在哪",不由本方法假装找得到。
            slug, _, relative = ref[len("work://"):].partition("/")
            root = work_root()
            if not root or not relative:
                state["reason"] = "本机没有手侧 work 根(OC_WORK_ROOT / ~/.oc/work);跨机时属正常"
                return state
            unit = os.path.join(root, slug, *relative.split("/"))
        elif ref.startswith("repo://"):
            slug, _, relative = ref[len("repo://"):].partition("/")
            record = projects.read(slug) or {}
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

        真相源是 Context 注册表(`context-registry.yaml`)的 `dir`,不在此硬编码 ——
        这正是 ADR 0085 ⑨ 修正 `dir` 之后才可能做的事(此前它零读者,且工作面三条全部错一级)。
        ★ADR 0086:经 `context_api()` 读,不再硬编码文件路径 —— 注册表改名时自动跟随。
          筛选条件 `tier == 1 and form == "doc"` 精确等价于旧的 `plane == "work"`。
        只把**开工与关单必备**的三份算作缺失:spec(要做什么)· plan(怎么做)·
        acceptance(做完的标准);qa/review/handoff 报告按需产出,不算缺。
        """
        required = {"spec": "spec.md", "plan": "plan.md"}
        try:
            entries = _repo.context_api().entries()
        except Exception:      # noqa: BLE001 —— 取不到注册表 = 检测不了,不假装「没缺」
            return ()
        out = {}
        for entry in entries:
            if entry.get("tier") != 1 or entry.get("form") != "doc":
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

    # 关单汇总的去向闭集 —— ★ADR 0086:从 Context 注册表**派生**,不再硬编码。
    # 此前 schema / validate-adr.py / 本处三份拷贝,漏改一处就静默漂移(实际发生过)。
    # 取不到注册表就让 brain 起不来 —— 与读门 fail-loud 同纪律,不静默降级成旧值。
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
        summary = {"documents": [], "harvest": {}, "pending": [],
                   "long_term_count": 0, "blocking": False}
        state = self.context_state(manifest)
        summary["root_ref"] = state["root_ref"]
        # ADR 0096:收割读的单元路径与 `context_state()` 必须是同一条解析 —— 两处各解一遍
        # 就会在 work:// 迁移这种时刻分头漂。故复用它算出来的 `unit`。
        unit = state.get("unit")
        if not unit or not os.path.isdir(unit):
            summary["reason"] = state.get("reason")
            return summary
        if not os.path.isdir(unit):
            summary["reason"] = state.get("reason")
            return summary
        grouped = {name: [] for name in self.HARVEST_DESTINATIONS}
        for path in sorted(glob.glob(os.path.join(unit, "**", "*.md"), recursive=True)):
            front = self._frontmatter(path)
            if not front:
                continue
            name = os.path.relpath(path, unit).replace(os.sep, "/")
            entries = [e for e in (front.get("harvest") or []) if isinstance(e, str)]
            summary["documents"].append({"file": name, "doc": front.get("doc"),
                                         "status": front.get("status"),
                                         "harvest_count": len(entries)})
            if front.get("status") not in ("done", "integrated") and not entries:
                # 还没走到收割那一步 —— 报出来,但不拦。
                summary["pending"].append("%s(status=%s)" % (name, front.get("status")))
            for entry in entries:
                destination, _, body = entry.partition(":")
                grouped.setdefault(destination.strip(), []).append(
                    {"file": name, "note": body.strip()})
        summary["harvest"] = {k: v for k, v in grouped.items() if v}
        summary["long_term_count"] = sum(
            len(grouped.get(name) or []) for name in self.LONG_TERM)
        return summary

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
                "concerns": self.concern_table(manifest),
                # 分发面(ADR 0096):要不要推总线(算出来的)+ 推过的那份过没过期。
                # 两者都是派生;`staleness.stale=True` 是跨机协作唯一会响的那个铃。
                "sharing": sharing_required(manifest),
                "staleness": self.staleness(manifest)}

    def cancel(self, workitem_ref, expected_revision, actor="workitem-runtime"):
        manifest = self.store.get(workitem_ref)
        if manifest["revision"] != expected_revision:
            raise WorkItemConflict("WorkItem revision changed")
        if manifest["status"] != "active":
            raise WorkItemConflict("terminal WorkItem is immutable")
        board, card_id = self._card_parts(manifest)
        result = self.kanban().cancel_subgraph(card_id, board=board)
        if result.get("error") or result.get("failed"):
            raise WorkItemError(result.get("error") or "failed to archive Cards: %s" % result["failed"])
        candidate = copy.deepcopy(manifest)
        candidate["status"] = "canceled"
        candidate["revision"] += 1
        candidate["updated_at"] = self.clock()
        self._validate(candidate)
        saved = self.store.replace(workitem_ref, candidate, expected_revision)
        receipt = self._write_receipt(
            saved, "canceled", actor, [saved["runtime"]["root_card_ref"]])
        return {"workitem": saved, "execution": result, "receipt": receipt}

    def _load_artifact_index(self, artifact_index_ref):
        """读 Artifact Index。**两种形态**:`work://`(中心 Memory 空间,现行)与
        `repo://`(存量,项目 repo 内)。

        ★ storage-convergence M2b:此前只认 `repo://`,而单元已被 ADR 0096 搬出项目 repo,
        且没有任何脚本会生成它 —— 于是 `accepted` 这条路走不完。两种都认,存量不迁也能关单。
        """
        if not isinstance(artifact_index_ref, str):
            raise WorkItemValidationError("artifact_index_ref must be a string")
        if artifact_index_ref.startswith("work://"):
            import memory_space
            path = memory_space.resolve(artifact_index_ref)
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
        import projects_registry
        project = projects_registry.read(parsed[0]) or {}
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
        manifest = self.store.get(workitem_ref)
        if manifest["revision"] != expected_revision:
            raise WorkItemConflict("WorkItem revision changed")
        if manifest["status"] != "active":
            raise WorkItemConflict("terminal WorkItem is immutable")
        board, card_id = self._card_parts(manifest)
        observation = self.kanban().card_observation(card_id, board=board)
        if observation.get("error") or (observation.get("card") or {}).get("status") != "done":
            raise WorkItemConflict("root Card must be done before WorkItem acceptance")
        project_slug = manifest["project_ref"][len("project://"):]
        # M2b:与 `workitem/api.py` 的字段校验对齐 —— 两种形态都必须属于本项目。
        # 前缀判定不放宽:属不属于本项目仍是硬闸,放开的只是"住在哪种介质里"。
        if not artifact_index_ref.startswith(("work://%s/" % project_slug,
                                              "repo://%s/" % project_slug)):
            raise WorkItemValidationError("Artifact Index must belong to the WorkItem Project")
        index = self.artifact_loader(artifact_index_ref)
        errors = self.contract.artifact_index_errors(index)
        if errors:
            raise WorkItemValidationError("; ".join(errors))
        if index.get("workitem_ref") != workitem_ref:
            raise WorkItemValidationError("Artifact Index belongs to another WorkItem")
        candidate = copy.deepcopy(manifest)
        candidate["artifact_index_ref"] = artifact_index_ref
        candidate["status"] = "accepted"
        candidate["revision"] += 1
        candidate["updated_at"] = self.clock()
        self._validate(candidate)
        saved = self.store.replace(workitem_ref, candidate, expected_revision)
        receipt = self._write_receipt(
            saved, "accepted", actor,
            [saved["runtime"]["root_card_ref"], artifact_index_ref])
        # 关单汇总(ADR 0085 ④):这单产生了什么 + 哪些留长期。**软的** —— 它在
        # accept 成功**之后**算,取不到就空着走,绝不回头拦一次已经成立的验收。
        try:
            harvest = self.harvest_summary(saved)
        except Exception as error:  # noqa: BLE001
            harvest = {"error": "%s: %s" % (type(error).__name__, error)}
        return {"workitem": saved, "receipt": receipt, "harvest": harvest}
