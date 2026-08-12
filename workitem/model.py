"""WorkItem 的**数据接口**(ADR 0103 · A3)—— 字段形状、约束与不变量。

## 它替代了什么

`workitem/core/workitem.schema.json`(378 行手写 JSON Schema)+
`workitem/api.py::validation_errors()` 里那些**跨字段规则**。两份事实源合成一份:
字段声明是唯一真相,JSON Schema 由 `domain.schema` 反射出来。

## 与前两个样本的三处不同

**① 主键是 typed ref,不是 slug。** `workitem://<project>/<id>` —— 所以它显式声明
`key_field=`。基座原来在 `key_field` 之外还硬编码了一道 slug 闸,A3 把那道去了
(声明了却不生效的契约点比没有更坏)。

**② 一半字段是嵌套对象。** `labels` / `context` / `execution_policy` / `runtime` /
`ask` / `ledger[]` 各有自己的键契约。用 `shape={...}` 声明 —— 与数组的 `item=`
同构,那个管元素,这个管键。

**③ truth 不在仓里。** store 是 `InjectedStore`:声明层只说契约,实现
(`oc.db` 事务 + 写时导出)由 brain-mcp 注入。所以这个模块**读不到任何实例**,
除非 brain-mcp 已经 `bind()` 过 —— 这是刻意的,声明层不该知道 SQLite 存在。

## 哪些规则**没有**搬进来

外键闭集(`project_ref` / `goal_refs` / `role_refs` / `hand_refs` / `workflow_refs`
/ `workflow_refs`)留在 `validation_errors()` 的参数上。它们要查**别的域**的
活数据,而声明层的依赖方向是 brain-mcp → domain → citizen,反过来引就成环。
同 `Project.area` 的处理:跨域引用查闭集、由 manager 在写路径上注入。

依赖面:stdlib + PyYAML。
"""
from domain import (Citizen, InjectedStore, derived, field, invariant, item,
                    nonempty, server_managed, transition_only)

# ── ref 形状(逐条搬自 workitem.schema.json 的 $defs)────────────────────────
SLUG = r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"
WORKITEM_ID = r"^wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$"
WORKITEM_REF = (r"^workitem://[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?/"
                r"wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$")
PROJECT_REF = r"^project://[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"
GOAL_REF = r"^goal://[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"
ROLE_REF = r"^agent://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$"
HAND_REF = r"^hand://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$"
PRINCIPAL_REF = r"^(?:principal|agent)://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$"
PROJECT_SLUG_EXPR = r"[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?"
WORK_UNIT_EXPR = r"wi_[a-z0-9][a-z0-9._-]*-[a-z0-9][a-z0-9-]*"
WORK_REF = r"^work://%s/%s$" % (PROJECT_SLUG_EXPR, WORK_UNIT_EXPR)
WORK_PATH_REF = r"^work://%s/%s/[^ ?#]{1,255}$" % (PROJECT_SLUG_EXPR, WORK_UNIT_EXPR)
# 一个 WorkItem 就是一个 Storage Work Unit,一个 Work Unit 就是一个 Backlog project。
# 三者共享同一对 `(project, unit)`；board ref 不再保存单段 id,也不再兼容项目级板。
BOARD_REF = r"^kanban://%s/%s$" % (PROJECT_SLUG_EXPR, WORK_UNIT_EXPR)
CARD_REF = (r"^kanban://%s/%s/"
            r"[A-Za-z0-9][A-Za-z0-9._~-]{0,127}$") % (
                PROJECT_SLUG_EXPR, WORK_UNIT_EXPR)
WORKFLOW_REF = r"^workflow://[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$"
SLUG_VALUE = SLUG
LEDGER_REF = r"^(new|(?:success|constraint|premise|not_this):[0-9]{1,3})$"

# fresh cutover 不保留 repo:// Context/Artifact Index 兼容。repo:// 仍可作为
# Artifact Index 内部的交付物指针,但 WorkItem 自身的 authority 只住 Storage work.unit。
CONTEXT_ROOT_REF = WORK_REF
ARTIFACT_INDEX_REF = (r"^work://%s/%s/artifact-index\.yaml$" %
                      (PROJECT_SLUG_EXPR, WORK_UNIT_EXPR))

# ── labels 的八个维度(与 workitem/core/labels.yaml 对账,见 §注册表闸)──────
KINDS = ("requirement", "feature", "bugfix", "research", "experiment", "decision",
         "operation", "maintenance", "migration", "incident", "security", "compliance",
         "documentation", "refactor", "performance", "quality", "support", "content",
         "growth", "integration", "automation", "deprecation", "procurement", "governance")
INTENTS = ("build", "repair", "validate", "learn", "decide", "operate", "protect",
           "simplify", "communicate", "grow")
SOURCES = ("founder", "customer", "partner", "agent", "monitor", "schedule",
           "workflow", "incident", "external")
IMPACTS = ("critical", "high", "medium", "low", "negligible")
URGENCIES = ("immediate", "soon", "normal", "whenever")
RISKS = ("critical", "high", "medium", "low", "none")
HORIZONS = ("today", "this-week", "this-cycle", "this-quarter", "later")

LEDGER_IDENTITY = ("ref", "verdict", "one_line", "card_ref")
CONCERN_SOURCES = (("success", "success_criteria", None),
                   ("constraint", "constraints", None),
                   ("premise", "premises", "ask"),
                   ("not_this", "not_this", "ask"))
_LEDGER_TARGETS = {"success": ("success_criteria", None),
                   "constraint": ("constraints", None),
                   "premise": ("premises", "ask"),
                   "not_this": ("not_this", "ask")}


class WorkItem(Citizen,
               store=InjectedStore("workitem", key="ref"),
               key="ref",
               # ⚠️ **存储列叫 `ref`,工具参数叫 `workitem_ref`** —— 两个名字,两件事。
               #    `oc.db` 的 `workitem` 表列名是 `ref`;而 `/ocwork` 与既有 MCP 工具
               #    自古用 `workitem_ref`。不解耦就会把一个存储实现细节泄漏成破坏性改名。
               key_param="workitem_ref",
               key_field=field(nonempty=True, pattern=WORKITEM_REF)):
    """一件业务工作项 —— 范围、验收判据、关注点台账与执行图绑定。

    **主键是 `workitem://<project>/<id>`,不是 `id`。** 两者都全局唯一,但 ref 带项目
    分区、`id` 不带 —— 按 id 查要扫全表并在撞车时 fail-closed(`get_by_id` 的
    `WorkItemCorrupt`)。用 ref 当主键,那条路根本不需要走。
    """

    # ⚠️ **声明顺序 == 落盘顺序**,逐字对齐 `workitem_service.compile()` 的 manifest 字面量。
    #    改顺序 = 改落盘字节 = 对等性证明 #2 直接红。
    schema_version: int = server_managed(1, choices=(1,))
    id: str = server_managed(None, pattern=WORKITEM_ID)
    project_ref: str = field(pattern=PROJECT_REF)
    title: str = nonempty(maxlen=160)
    objective: str = nonempty(maxlen=8000)
    goal_refs: list = field(factory=list, maxitems=64, uniqueitems=True,
                            item=item(pattern=GOAL_REF))
    success_criteria: list = nonempty(factory=list, maxitems=64,
                                      item=item(minlen=1, maxlen=2000))
    constraints: list = field(factory=list, maxitems=64,
                              item=item(minlen=1, maxlen=2000))
    # `ask`(ADR 0095)缺省是 None 而不是 {} —— "没跑过 /ask" 与 "跑了但什么都没抽出来"
    # 是两回事,把前者压成后者就丢了「这件活没有锚」这个信息。
    # ⚠️ 嵌套键有**两个不同**的概念,别混:`required=` 是「这个键必须在」,
    #    `annotation=X | None` 是「这个值可以是 null」。schema 里
    #    `required: [revision]` + `revision: oneOf[null, string]` 就是「必须在、可为空」。
    #    只给 required 不给可空注解 → 一条合法的 `revision: null` 会被判成缺必填。
    ask: dict | None = field(shape={
        "verbatim": field(maxlen=8000, annotation=str),
        "premises": field(maxitems=32, annotation=list,
                          item=item(minlen=1, maxlen=2000, annotation=str)),
        "not_this": field(maxitems=32, annotation=list,
                          item=item(minlen=1, maxlen=2000, annotation=str)),
    })
    # 台账**只增不改**,由 `@append` 写。`at`/`acked` 是 server_managed(在元素层面
    # 由 manager 的 server_fields 盖),这里只声明形状。
    ledger: list = field(factory=list, maxitems=512, item=item(
        annotation=dict,
        shape={
            "ref": field(pattern=LEDGER_REF, annotation=str),
            "verdict": field(choices=("met", "shifted", "broken", "new"), annotation=str),
            "one_line": field(minlen=1, maxlen=600, annotation=str),
            "evidence_ref": field(minlen=1, maxlen=400, annotation=str | None),
            "card_ref": field(pattern=CARD_REF, annotation=str | None),
            "acked": field(annotation=bool | None),
            "at": field(minlen=1, maxlen=64, annotation=str),
        },
        required=("ref", "verdict", "one_line", "at")))
    labels: dict = field(shape={
        "kind": field(choices=KINDS, annotation=str),
        "intent": field(choices=INTENTS, annotation=str),
        "source": field(choices=SOURCES, annotation=str),
        "impact": field(choices=IMPACTS, annotation=str),
        "urgency": field(choices=URGENCIES, annotation=str),
        "risk": field(choices=RISKS, annotation=str),
        "horizon": field(choices=HORIZONS, annotation=str),
        "tags": field(maxitems=32, uniqueitems=True, annotation=list,
                      item=item(minlen=1, maxlen=64, pattern=SLUG_VALUE, annotation=str)),
    }, required=("kind", "intent", "source", "impact", "urgency", "risk",
                 "horizon", "tags"))
    # Context 单元的**身份**,恒定不变。位置不进 ref(ADR 0096 · storage-convergence M3)。
    context: dict = server_managed(None, shape={
        "root_ref": field(pattern=CONTEXT_ROOT_REF, annotation=str),
        "revision": field(minlen=1, maxlen=160, annotation=str | None),
    }, required=("root_ref", "revision"))
    execution_policy: dict = field(shape={
        "coordinator_role_ref": field(pattern=ROLE_REF, annotation=str | None),
        "required_role_refs": field(maxitems=64, uniqueitems=True, annotation=list,
                                    item=item(pattern=ROLE_REF, annotation=str)),
        "allowed_role_refs": field(maxitems=128, uniqueitems=True, annotation=list,
                                   item=item(pattern=ROLE_REF, annotation=str)),
        "preferred_hand_refs": field(maxitems=32, uniqueitems=True, annotation=list,
                                     item=item(pattern=HAND_REF, annotation=str)),
        "allowed_hand_refs": field(maxitems=64, uniqueitems=True, annotation=list,
                                   item=item(pattern=HAND_REF, annotation=str)),
        "workflow_ref": field(pattern=WORKFLOW_REF, annotation=str | None),
        # 由 manager 从 autonomy + labels 编译；Runner/Driver 只能消费和收窄。
        # optional 是为既有 durable WorkItem 的滚动升级兼容；所有新建/更新都会补齐。
        "tool_policy": field(annotation=dict | None, shape={
            "version": field(choices=(1,), annotation=int),
            "filesystem": field(choices=("read-only", "workspace-write"), annotation=str),
            "shell": field(annotation=bool),
            "network": field(annotation=bool),
            "derived_from": field(annotation=dict, shape={
                "autonomy": field(minlen=1, maxlen=32, annotation=str),
                "risk": field(minlen=1, maxlen=32, annotation=str),
                "intent": field(minlen=1, maxlen=32, annotation=str),
                "kind": field(minlen=1, maxlen=32, annotation=str),
            }, required=("autonomy", "risk", "intent", "kind")),
        }, required=("version", "filesystem", "shell", "network", "derived_from")),
    }, required=("coordinator_role_ref", "required_role_refs", "allowed_role_refs",
                 "preferred_hand_refs", "allowed_hand_refs", "workflow_ref"))
    # 执行图绑定。**工具改不了** —— 它由 `bind_root()` 与 kanban 的实况写。
    runtime: dict = server_managed(None, shape={
        "board_ref": field(pattern=BOARD_REF, annotation=str),
        "root_card_ref": field(pattern=CARD_REF, annotation=str | None),
        "binding_state": field(choices=("pending", "bound", "failed"), annotation=str),
        "last_error": field(minlen=1, maxlen=500, annotation=str | None),
    }, required=("board_ref", "root_card_ref", "binding_state", "last_error"))
    # 只能经 `workitem_accept` 那次迁移写 —— 它是**那次迁移的证据**,不是可编辑数据。
    artifact_index_ref: str | None = transition_only(None, pattern=ARTIFACT_INDEX_REF)
    status: str = transition_only("active", choices=("active", "accepted", "canceled"))
    created_by_ref: str = server_managed(None, pattern=PRINCIPAL_REF)
    # 溯源不是身份:由落卡路径写,不由人 patch(ADR 0089 ③)。
    planner_ref: str | None = server_managed(None, pattern=ROLE_REF)
    autonomy: str | None = field(choices=("mode-a", "mode-b"))
    created_at: str = server_managed(None, nonempty=True)
    updated_at: str = server_managed(None, nonempty=True)
    revision: int = server_managed(1, minimum=1)

    # ── 派生视图(不存储)──────────────────────────────────────────────────
    @derived
    def open_concerns(self):
        """未 ack 的 `broken` —— `/next` 的第 5 类注意力。

        它与其余四类的区别是**它不要你动手,它要你改主意**:一条你当初写下的判断
        被现实推翻了。这是「问错了问题」在执行期唯一的现形机会,所以它必须打断人。
        """
        out = []
        for index, entry in enumerate(self.ledger or []):
            if entry.get("verdict") == "broken" and not entry.get("acked"):
                out.append({"index": index, **{k: entry.get(k) for k in
                                               ("ref", "one_line", "evidence_ref",
                                                "card_ref", "at")}})
        return out

    @derived
    def concern_table(self):
        """关注点 × 最新判定 —— `/result` 渲染的那张表。

        每个 `ref` 取按 `at` 排序的**末条**作为"现在怎样",完整历史仍在 `ledger` 里 ——
        表是视图,台账是真相。
        """
        latest, appeared = {}, []
        for entry in self.ledger or []:
            ref = entry.get("ref")
            if ref == "new":
                appeared.append(entry)
                continue
            previous = latest.get(ref)
            if previous is None or str(entry.get("at") or "") >= str(previous.get("at") or ""):
                latest[ref] = entry
        rows = []
        for prefix, name, container in CONCERN_SOURCES:
            holder = (self.ask or {}) if container else self
            values = (holder.get(name) if isinstance(holder, dict)
                      else getattr(holder, name, None)) or []
            for index, text in enumerate(values):
                ref = "%s:%d" % (prefix, index)
                entry = latest.get(ref) or {}
                rows.append({"ref": ref, "kind": prefix, "text": text,
                             "verdict": entry.get("verdict"),
                             "one_line": entry.get("one_line"),
                             "evidence_ref": entry.get("evidence_ref"),
                             "card_ref": entry.get("card_ref")})
        return {"concerns": rows, "surfaced": appeared,
                "unanswered": [r["ref"] for r in rows if r["verdict"] is None],
                "open_broken": self.open_concerns}

    def _concerns(self, prefix):
        """一个 ledger `ref` 前缀指向的那个数组。台账锚点闸用它。"""
        name, container = _LEDGER_TARGETS[prefix]
        if container:
            holder = getattr(self, container, None)
            return (holder.get(name) or []) if isinstance(holder, dict) else []
        return getattr(self, name, None) or []

    # ── 不变量(schema 说不出来的跨字段规则)────────────────────────────────
    #
    # 逐条搬自 `workitem/api.py::validation_errors()` 与 `_ledger_errors()`。
    # **外键闭集不在这里** —— 那要查别的域的活数据,见模块 docstring。

    @invariant()
    def ledger_rows_are_anchored(self):
        """台账每一行必须锚在**人真的写下过**的关注点上(ADR 0095 §5.1)。

        schema 只能钉住每行的形状;钉不住"这行在回答谁"。一行没有锚 =
        一份谈"agent 做了什么"而不是"人在意什么"的汇报 —— 那正是台账存在要防的失败。
        """
        for position, entry in enumerate(self.ledger or []):
            if not isinstance(entry, dict):
                continue
            ref, verdict = str(entry.get("ref") or ""), entry.get("verdict")
            label = "ledger[%d]" % position
            if verdict == "new" and ref != "new":
                raise AssertionError("%s verdict 'new' 要求 ref 'new'" % label)
            if ref == "new" and verdict != "new":
                raise AssertionError("%s ref 'new' 要求 verdict 'new'" % label)
            if ref != "new":
                prefix, _, index = ref.partition(":")
                if prefix not in _LEDGER_TARGETS:
                    raise AssertionError("%s 未知的台账 ref 前缀:%s" % (label, prefix))
                if not (index.isdigit() and int(index) < len(self._concerns(prefix))):
                    raise AssertionError("%s 台账 ref 越界:%s" % (label, ref))
            if entry.get("acked") and verdict != "broken":
                raise AssertionError("%s 只有 broken 条目能被 ack" % label)

    @invariant()
    def counter_examples_are_not_restatements(self):
        """`ask.not_this` 不许照抄 `success_criteria`。

        伪造反例最便宜的办法就是把正例复述一遍。这条**零假阳**地抓住那个形状。
        """
        if not isinstance(self.ask, dict):
            return
        restated = sorted(set(self.ask.get("not_this") or [])
                          & set(self.success_criteria or []))
        if restated:
            raise AssertionError("ask.not_this 不许复述 success_criteria:%s" % restated)

    @invariant()
    def role_allow_list_is_consistent(self):
        """有 allow-list 时,required 必须是它的子集、coordinator 必须在其中。

        allow-list 存在却不含必需角色 = 这件活**永远派不出去**,而那个矛盾只有
        在派活失败时才现形。放在写路径上,建的时候就弹回。
        """
        policy = self.execution_policy or {}
        required = set(policy.get("required_role_refs") or [])
        allowed = set(policy.get("allowed_role_refs") or [])
        coordinator = policy.get("coordinator_role_ref")
        if allowed and not required <= allowed:
            raise AssertionError("required_role_refs 必须是 allowed_role_refs 的子集")
        if coordinator and allowed and coordinator not in allowed:
            raise AssertionError("coordinator_role_ref 必须属于 allowed_role_refs")

    @invariant()
    def hand_allow_list_is_consistent(self):
        policy = self.execution_policy or {}
        preferred = set(policy.get("preferred_hand_refs") or [])
        allowed = set(policy.get("allowed_hand_refs") or [])
        if allowed and not preferred <= allowed:
            raise AssertionError("preferred_hand_refs 必须是 allowed_hand_refs 的子集")

    @invariant()
    def refs_belong_to_the_project(self):
        """Context 单元以本 WorkItem 为身份；Artifact Index 只住该单元的固定位置。"""
        slug = str(self.project_ref or "").replace("project://", "", 1)
        prefix = "work://%s/" % slug
        own_unit_prefix = "%s%s-" % (prefix, self.id or "")
        root_ref = (self.context or {}).get("root_ref") or ""
        if self.project_ref and not root_ref.startswith(prefix):
            raise AssertionError("context.root_ref 必须属于 project_ref")
        if self.id and not root_ref.startswith(own_unit_prefix):
            raise AssertionError("context.root_ref 必须使用本 WorkItem id 命名单元")
        for name, value in (("context.root_ref", root_ref),
                            ("artifact_index_ref", self.artifact_index_ref or "")):
            if ".." in value.split("/"):
                raise AssertionError("%s 不许含路径穿越" % name)
        expected_index = "%s/artifact-index.yaml" % root_ref
        if self.artifact_index_ref and self.artifact_index_ref != expected_index:
            raise AssertionError("artifact_index_ref 必须是当前 Work Unit 的 artifact-index.yaml")

    @invariant()
    def runtime_binding_is_coherent(self):
        """`binding_state` 与 `root_card_ref`/`last_error` 的三态一致性。

        板与 Context unit 必须共享同一 `(project, unit)`。这是一个稳定身份,不是
        `bind_root` 临时做的物理映射；任何不一致都在写入 WorkItem 时被拒。
        """
        runtime = self.runtime or {}
        board = runtime.get("board_ref")
        expected_board = board_ref_for_context((self.context or {}).get("root_ref"))
        root = runtime.get("root_card_ref")
        binding = runtime.get("binding_state")
        last_error = runtime.get("last_error")
        if board != expected_board:
            raise AssertionError("runtime.board_ref 必须与 context.root_ref 使用同一 project/unit")
        if root and not str(root).startswith(str(board or "") + "/"):
            raise AssertionError("runtime.root_card_ref 必须属于 runtime.board_ref")
        if binding == "pending" and root is not None:
            raise AssertionError("pending 的 WorkItem 不该有 root_card_ref")
        if binding == "bound" and root is None:
            raise AssertionError("bound 的 WorkItem 必须有 root_card_ref")
        if binding == "bound" and last_error is not None:
            raise AssertionError("bound 的 WorkItem 不该留着 last_error")
        if binding == "failed" and not last_error:
            raise AssertionError("failed 的 WorkItem 必须有 last_error")

    @invariant()
    def accepted_requires_evidence(self):
        """终态 `accepted` 的两个硬前提:root Card 已绑、Artifact Index 在。"""
        if self.status != "accepted":
            return
        if (self.runtime or {}).get("binding_state") != "bound":
            raise AssertionError("accepted 的 WorkItem 需要一张绑好的 root Card")
        if not self.artifact_index_ref:
            raise AssertionError("accepted 的 WorkItem 需要 artifact_index_ref")


def ledger_key(entry):
    """台账去重键。`@append(identity=LEDGER_IDENTITY)` 与读侧共用同一条。"""
    return tuple(entry.get(name) for name in LEDGER_IDENTITY)


def board_ref_for_context(root_ref):
    """把 Context unit 身份机械投影成唯一 Backlog board ref。

    只接受现行 `work://<project>/<unit>`；缺段或多余路径一律拒绝,绝不猜。
    """
    text = str(root_ref or "")
    if text.startswith("work://"):
        tail = text[len("work://"):]
        parts = tail.split("/", 1)
    else:
        return None
    if len(parts) != 2 or not all(parts) or "/" in parts[1]:
        return None
    return "kanban://%s/%s" % (parts[0], parts[1])


def workitem_ref(project_ref, workitem_id):
    """`project://<slug>` + `wi_<id>` → 主键。**唯一的拼法**,别在别处再拼一次。"""
    slug = str(project_ref or "").replace("project://", "", 1)
    return "workitem://%s/%s" % (slug, workitem_id)


__all__ = ["WorkItem", "board_ref_for_context", "ledger_key", "workitem_ref", "LEDGER_IDENTITY",
           "CONCERN_SOURCES", "WORKITEM_REF", "WORKITEM_ID"]
