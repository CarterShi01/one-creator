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
))
UPDATE_FIELDS = frozenset((
    "title", "objective", "goal_refs", "success_criteria", "constraints",
    "labels", "execution_policy",
    # 自治档位**可改**(使用分层 W3):它是业务意图("这件活你全包"),不是溯源。
    # 与 planner_ref 的区别就在这里 —— 后者是"谁拆的",改它等于篡改历史。
    "autonomy",
))
_SLUG_PART = re.compile(r"[^a-z0-9]+")


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def title_slug(value):
    slug = _SLUG_PART.sub("-", str(value or "").lower()).strip("-")
    return (slug[:48].strip("-") or "workitem")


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
            "constraints", "labels", "context", "execution_policy", "created_by_ref",
        )
        return all(existing.get(field) == candidate.get(field) for field in fields)

    def compile(self, draft, created_by_ref, request_id=None):
        draft = copy.deepcopy(draft or {})
        unknown = sorted(set(draft) - CREATE_FIELDS)
        if unknown:
            raise WorkItemValidationError("unknown WorkItem fields: %s" % unknown)
        # `autonomy` 与 goal_refs/constraints/execution_policy 同列**可省**:
        # 档位是"这件活你全包吗"的业务意图,建的时候多数人还没想过 —— 逼填只会逼出假值。
        required = CREATE_FIELDS - {"goal_refs", "constraints", "execution_policy", "autonomy"}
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
            "labels": copy.deepcopy(draft.get("labels")),
            "context": {
                "root_ref": "repo://%s/docs/work/%s-%s" % (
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
        if not ref.startswith("repo://"):
            state["reason"] = "context.root_ref 不是 repo:// 引用"
            return state
        slug, _, relative = ref[len("repo://"):].partition("/")
        record = projects.read(slug) or {}
        root = record.get("local_workdir")
        if not root or not relative:
            state["reason"] = "项目 %s 在本机无 local_workdir(跨机时属正常)" % slug
            return state
        unit = os.path.join(root, *relative.split("/"))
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
        if not state.get("root_ref", "").startswith("repo://"):
            return summary
        slug, _, relative = state["root_ref"][len("repo://"):].partition("/")
        root = (projects.read(slug) or {}).get("local_workdir")
        if not root or not relative:
            summary["reason"] = state.get("reason")
            return summary
        unit = os.path.join(root, *relative.split("/"))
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
                "context": self.context_state(manifest)}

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
        if not isinstance(artifact_index_ref, str) or not artifact_index_ref.startswith("repo://"):
            raise WorkItemValidationError("artifact_index_ref must be repo://")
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
        if not artifact_index_ref.startswith("repo://%s/" % project_slug):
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
