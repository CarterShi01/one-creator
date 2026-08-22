"""Composition root for brain-mcp kernel ports."""

def wire_storage_custody(memory_space):
    """Select the complete Storage graph when a root is configured.

    Presence is an all-or-nothing startup decision: no fallback reads and no
    per-store switches are installed here. ``wire(required_storage=True)`` is
    the production server gate; the optional path exists only for isolated
    library tests that inject temporary stores directly.

    Thin forward to `kernel/storage_port.py::wire_storage_custody` — the
    implementation lives there so standalone diagnostics under `domains/`/
    `offline/` can call it without importing `app/` (selftest_architecture.py
    §不变量2b). Kept here too since this is still the name the production
    server path and existing storage-ops seam tests call.
    """
    import storage_port
    return storage_port.wire_storage_custody(memory_space)


def wire(*, required_storage=False):
    import cron_runner
    import cron_tools
    import declare_api
    import hermes_native
    import kanban_tools
    import memory_center
    import memory_space
    import memory_tools
    import plan_tools
    import projects_registry
    import project_scope
    import records_tools
    import resource_tools
    import activity_runtime
    import oc_app_bridge
    import runner_execution
    import runner_routing
    import scope
    import surface
    import team_tools
    import team_drafts
    import users_store
    import workitem_dispatch
    import workitem_service
    import mutation_contract

    storage_selected = wire_storage_custody(memory_space)
    if required_storage and not storage_selected:
        raise RuntimeError(
            "OC_STORAGE_ROOT is required; Brain MCP has no legacy business-data fallback")

    # Public domain surfaces use explicit OC App controllers and repositories.
    # No legacy citizen Manager or reflection binding participates in startup.
    mutation_contract.bind_explicit_approval_consumer(records_tools.consume_approval_binding)

    scope.register("can_see", workitem_dispatch.can_see)
    surface.register_active_ids(users_store.active_ids)
    project_scope.register_board_ports(
        exists=kanban_tools.board_known,
        known=kanban_tools.known_boards,
    )
    memory_tools.register_projects(
        root=projects_registry.root,
        list_all=projects_registry.list_all,
    )
    memory_center.register_project_members(projects_registry.members_of)
    resource_tools.register_project_dir(projects_registry.project_dir)
    workitem_dispatch.register_project_members(projects_registry.members_of)
    workitem_dispatch.register_role_hand(team_tools.role_hand)
    runner_routing.register_role_placements(team_tools.role_placements)
    # Presence moved to the Activity domain, which owns the observation and the
    # rule for when one is still meaningful. Placement asks for seats that
    # already passed that rule; it no longer carries a second copy of it.
    # 观测域自己不 import 别的域(不变量 2)。当前执行属于 work、角色放置属于 team,
    # 两者由组装层传进去 —— 与上面 `register_role_placements` 同一条纪律。
    activity_runtime.configure(work_source=runner_execution.list_active,
                               role_placements=team_tools.role_placements,
                               query=oc_app_bridge.activity_query,
                               schedulable=oc_app_bridge.activity_schedulable,
                               beat_port=oc_app_bridge.activity_beat)
    runner_routing.register_presence(activity_runtime.schedulable_nodes)
    # ⚠️ **这是「哪些 Role 进入统一 Runner 候选面」的唯一注册点。** 改造前它与下面 `register_run_plane(
    #    external_executor=…)` 并存,各写各的状态(`kanban_tools._PORTS` vs
    #    `kanban_backlog_run._PLANE`),只改一处就会让门面与执行面对同一个角色给出不同答案
    #    —— 而后果是静默的(`awaiting_hand` 与 `active_runs.holder` 各判各的)。
    #    现在 `kanban_tools.register_external_executor` 转发到 run 面那一份,下面不再重复传。
    kanban_tools.register_external_executor(team_tools.external_executor)
    team_drafts.register_team_upsert(declare_api.team_upsert)
    plan_tools.register_workitem_service_factory(workitem_service.WorkItemService)
    plan_tools.register_planner_recorder(oc_app_bridge.workitem_record_planner)
    # assignee 判据源:execution 只要「合法角色名闭集」这件事,不该 import team
    # (结构不变量 2:跨域只经 ref)。接线是组装层的活 —— 就是这里。
    plan_tools.register_roster_port(team_tools.roster_role_names)
    # execution 只要「一个 unit 住在哪」,不该 import memory 域(结构不变量 2)。
    import backlog_backend
    import memory_space
    backlog_backend.register_memory_space(projects=memory_space.projects,
                                          units=memory_space.units,
                                          unit_dir=memory_space.unit_dir)
    # work 的卡信箱不该 import execution —— 同上,把那条隐式契约接成显式四格。
    # ⚠️ `write_lock` 必须是后端**那一把**锁,不能新建一把:卡信箱的写与后端的写
    #    要串行,各持各的等于没锁。
    import card_mailbox
    card_mailbox.register_card_backend(get_card=backlog_backend.get_card,
                                       list_cards=backlog_backend.list_cards,
                                       run_cli=backlog_backend._cli,
                                       write_lock=backlog_backend._WRITE_LOCK)
    # NOTES/FINDING 写了要留一条痕迹,好让 `work_changes` 知道"有新内容",不用回去调
    # 已经明确不实现的 `comments_since`(卡上的话被四条边取代之后,那条游标就没有意义了)。
    import run_outbox
    card_mailbox.register_outbox(run_outbox.emit)
    import kanban_backlog_facade
    kanban_backlog_facade.register_outbox_signals(run_outbox.latest_signals)
    # execution 的 run 面(ADR 0110 阶段 D)只要「一个定序点」+「一条事件流」这两件事,
    # 不该 import work 域 —— 同上,接成端口。
    # ⚠️ 无条件接线。(改造前这里注释写「不看 `OC_CARD_BACKEND`,走不走这条路是
    #    `kanban_tools` 末尾那个开关的事」—— 那个开关已随 Hermes kanban 一起拆掉,
    #    ADR 0112:不再有第二条路可选,只剩这一条。)
    import kanban_backlog_run
    import run_outbox
    import work_lease
    # `external_executor` 不在这里传 —— 它的唯一注册点是上面那行
    # `kanban_tools.register_external_executor`(本函数转发到同一个 `_PLANE`)。
    # `records`(2026-08-12):取代 `run_outcomes.sync()` 那趟已经全量空转的周期扫描 ——
    # `complete`/`cancel` 收尾时直接写 Records,不用等一趟事后翻译。
    kanban_backlog_run.register_run_plane(lease=work_lease, outbox=run_outbox,
                                          records=records_tools.append)
    workitem_service.configure_ports(
        kanban_factory=lambda: kanban_tools,
        record_append=records_tools.append,
        memory_parse_work_ref=memory_space.parse_work_ref,
        memory_resolve=memory_space.resolve,
        memory_create_unit=memory_center.create_unit,
        project_read=projects_registry.read,
    )
    workitem_service.configure_authority_provider(oc_app_bridge.workitem_authorities)
    cron_tools.register_cron_jobs(hermes_native.cron_jobs)
    cron_runner.register_hermes(lambda: hermes_native)

    # Goal/Project/Team/ProjectIntent public surfaces are composed through
    # explicit oc_app controllers.  Do not initialize their retired Manager
    # ports during production startup; the named helpers below remain only as
    # isolated differential-test seams until their legacy roots are removed.
    _wire_workitem_citizen()


def wire_workitem_citizen(service=None, store=None):
    """`_wire_workitem_citizen` 的显式版:**把端口接到给定的 service/store 上**。

    离线选测要的是同一套接线、不同的底料(临时目录的 store + 假看板 + 假回执),
    而**不是第二份接线** —— 第二份会漂,漂了之后测的就不是线上那条路
    (本轮 `selftest_ledger` / `selftest_workitem_api` 都栽在"假件比真件宽松")。

    `service=None` 时行为与原来逐字相同(惰性构造真 `WorkItemService`)。
    """
    return _wire_workitem_citizen(service=service, store=store)


def _wire_workitem_citizen(service=None, store=None):
    """workitem 公民的 store 绑定与端口注入(ADR 0103 · A3 · G5/G6)。

    **它比前三个公民重得多,而那正是这个域的实情**:goal/project/team 的写路径是
    纯声明层动作(读旧值 · 合并 · 落盘 · 跑校验脚本);workitem 的 `accept` 要问
    Brain Execution「root Card 是不是 done」、读 Artifact Index、跑孤儿闸、写回执、算收割摘要。

    那些是**运行期动作**(要网络 / SQLite / 文件系统),声明层的依赖面是
    stdlib + PyYAML,给不了实现,也**不给默认实现** —— 没注入就响亮失败。

    ⚠️ 这些端口里**只有一部分是过渡件**。`clock`/`authorities` 会随 G8 收窄;
    `kanban`/`receipt`/`harvest`/`artifact_index` 是**长期端口** ——
    Brain Execution 与中心 Memory 是运行态,声明层永远不该知道它们的存储细节
    (同 lane-b 对 team 的 `routing_surface` 的判断,ADR 0051 同款判据)。
    """
    import _repo
    import oc_app_bridge
    import workitem_operations
    import workitem_resources
    import workitem_service
    import context_compiler
    import memory_space
    import storage_port

    def _service():
        return service if service is not None else workitem_service.WorkItemService()

    def _card_done(manifest):
        service = _service()
        board, card_id = service._card_parts(manifest)
        observation = service.kanban().card_observation(card_id, board=board)
        return not observation.get("error") and \
            (observation.get("card") or {}).get("status") == "done"

    def _cancel_subgraph(manifest):
        service = _service()
        runtime = manifest.get("runtime") or {}
        board_ref = str(runtime.get("board_ref") or "")
        root_ref = str(runtime.get("root_card_ref") or "")
        if root_ref and root_ref.startswith(board_ref + "/"):
            board, card_id = service._card_parts(manifest)
            return service.kanban().cancel_subgraph(card_id, board=board)

        # 绑 root 失败的 WorkItem 仍必须能被人取消。旧接线一上来调用
        # `_card_parts()`，会把这种 durable recovery state 永久锁成 active。
        # 先按 bind_root 的幂等 marker 找可能已经落下的半成品卡；没有板/没有卡
        # 就是“无执行子图可清”，可以继续做 WorkItem 状态迁移与 Context 退役。
        if runtime.get("binding_state") != "failed" or not board_ref.startswith("kanban://"):
            service._card_parts(manifest)       # 保留原有 validation 错误形状
        board = board_ref[len("kanban://"):]
        kanban = service.kanban()
        if not kanban.board_known(board):
            return {"ok": True, "root_id": None, "archived": [], "failed": []}
        marker = "oc-workitem:%s" % manifest.get("id")
        found = kanban.find_by_created_by(marker, board=board, include_archived=True)
        if found.get("error"):
            return {"error": found["error"]}
        cards = list(found.get("cards") or [])
        if len(cards) > 1:
            return {"error": "multiple Backlog Cards share WorkItem marker"}
        if not cards:
            return {"ok": True, "root_id": None, "archived": [], "failed": []}
        card_id = cards[0].get("id")
        if not card_id:
            return {"error": "WorkItem marker Card has no id"}
        return service.kanban().cancel_subgraph(card_id, board=board)

    workitem_resources.configure_resolver(memory_space.resolve)
    resource_surface = workitem_resources.WorkItemBodyResources()
    runtime_ports = {
        "card_done": _card_done,
        "cancel_subgraph": _cancel_subgraph,
        "artifact_index": lambda ref, index_ref: _validated_index(_service(), ref, index_ref),
        "orphan_gate": lambda: __import__("oc_app.domains.workitem.models", fromlist=["closeout_contract_errors"]).closeout_contract_errors(),
        "receipt": lambda manifest, outcome, actor, evidence: _service()._write_receipt(
            manifest, outcome, actor, evidence),
        "harvest": lambda manifest: workitem_operations.harvest_summary(_service(), manifest),
        "retire_context": _retire_context,
    }
    # The public MCP bridge invokes oc_app directly, including isolated tests
    # that inject a store.  No branch may compose the retired Manager: keeping
    # a test-only import here would still make deletion of project/ unsafe.
    # Bind the same Host
    # evidence ports here instead of letting it inspect the transitional
    # Manager's private port registry.
    oc_app_bridge.configure_workitem_runtime_ports(**runtime_ports)
    class _ServiceWorkItemRepository:
        """Adapt the explicitly injected isolated-test store to oc_app's port.

        Production does not instantiate this adapter: its aggregate repository
        is the central Object DB.  It lets the root-saga test vary only the
        host ports without resurrecting a Manager write path.
        """
        def item(self, ref):
            from oc_app.domains.workitem.models import WorkItem
            try:
                row = _service().store.get(ref)
            except Exception as error:
                if type(error).__name__ == "WorkItemNotFound":
                    raise KeyError(ref) from error
                raise
            return WorkItem.model_validate({"ref": ref, **row})

        def put(self, item, *, expected_revision):
            document = item.model_dump(mode="json", exclude_none=True)
            document.pop("ref", None)
            # The isolated legacy-store schema predates optional-field
            # omission: these runtime placeholders are required there even
            # when their value is null.  Keep this representation conversion
            # inside the test adapter, never in the oc_app aggregate.
            document["artifact_index_ref"] = item.artifact_index_ref
            runtime = document.setdefault("runtime", {})
            runtime.setdefault("root_card_ref", item.runtime.root_card_ref)
            runtime.setdefault("last_error", item.runtime.last_error)
            # The legacy private-store schema requires all six policy keys,
            # including explicit nulls.  oc_app correctly omits optional
            # fields from its canonical JSON; normalize only at this isolated
            # compatibility-store boundary.
            policy = document.setdefault("execution_policy", {})
            for name, value in (("coordinator_role_ref", None),
                                ("required_role_refs", []),
                                ("allowed_role_refs", []),
                                ("preferred_hand_refs", []),
                                ("allowed_hand_refs", []),
                                ("workflow_ref", None)):
                policy.setdefault(name, value)
            if expected_revision is None:
                _service().store.create(document)
                return True
            _service().store.replace(item.ref, document, expected_revision)
            return False

    def _workitem_repository():
        return _ServiceWorkItemRepository() if service is not None else None

    def _authority_contains(kind, ref):
        return ref in set((_service().authority_provider() or {}).get(kind) or [])

    workitem_operations.configure(
        create_with_root=lambda runtime, draft, created_by_ref, request_id:
        oc_app_bridge.workitem_create_operation(
            "workitem_create", {**draft, "created_by_ref": created_by_ref,
                                "request_id": request_id}, service=runtime,
            repository=_workitem_repository(),
            project_exists=lambda ref: _authority_contains("project_refs", ref),
            goal_exists=lambda ref: _authority_contains("goal_refs", ref)))
    workitem_service.configure_runtime_persistence(
        persist_runtime=lambda ref, **outcome: oc_app_bridge.workitem_bind_runtime_operation(
            ref, repository=_workitem_repository(), **outcome))
    import accept_work
    accept_work.configure(accept=lambda workitem_ref, artifact_index_ref, expected_revision:
                          oc_app_bridge.workitem_accept_operation(
                              "workitem_accept", {
                                  "workitem_ref": workitem_ref,
                                  "artifact_index_ref": artifact_index_ref,
                                  "expected_revision": expected_revision,
                              }))
    import abandon_work
    abandon_work.configure(cancel=lambda workitem_ref, expected_revision:
                           oc_app_bridge.workitem_cancel_operation(
                               "workitem_cancel", {"workitem_ref": workitem_ref,
                                                   "expected_revision": expected_revision},
                               repository=_workitem_repository(), ports=runtime_ports))


def _retire_context(manifest):
    """Archive the Work Unit when its WorkItem reaches a terminal state.

    Missing units are valid because a WorkItem may close before materialization.
    """
    import memory_space

    from oc_app.domains.workitem.models import work_unit_ref

    try:
        unit_ref = work_unit_ref((manifest or {}).get("context"))
    except (TypeError, ValueError) as error:
        return {"ok": False, "error": str(error)}
    parsed = memory_space.parse_work_ref(unit_ref)
    if parsed is None:
        return {"ok": False, "error": "bad Work Unit ref: %s" % unit_ref}
    project, unit, _ = parsed
    return memory_space.archive_unit(project, unit)


def _board_view(project):
    """`board://<project>/mine` 的实现 —— 读 Brain Execution 的**运行态**。

    留在 brain-mcp 是因为它读的是 kanban,不是 OC 的声明数据(ADR 0101:
    execution 不是一级公民,是 ③ 控制面的 adapter)。
    """
    import board_resources
    return board_resources.read("board://%s/mine" % project)


def _validated_index(service, workitem_ref, artifact_index_ref):
    """读 Artifact Index 并跑它自己的 schema 闸。

    **形状校验留在这里而不是 manager** —— `artifact_index_errors` 要 `jsonschema`,
    而声明层的依赖面是 stdlib + PyYAML。manager 只判「它指不指回本 WorkItem」,
    那是**领域判断**;「它是不是一份合法的 Artifact Index」是契约件的事。
    """
    index = service.artifact_loader(artifact_index_ref)
    errors = service.contract.artifact_index_errors(index)
    if errors:
        from workitem_errors import WorkItemValidationError
        raise WorkItemValidationError("; ".join(errors))
    return index


def _wire_team_citizen():
    """team 公民的端口注入(ADR 0103 B4 · G5)。

    ⚠️ **与 goal/project 不同,这里注入的还不只是 egress。** team 的读面逻辑
    (project 收窄 · selector 收窄 · 路由面渲染 · 候选资源撮合)今天仍住在
    `brain-mcp/domains/team/{team_tools,routing}.py`,而声明层只许
    `stdlib + yaml + domain`。所以 G5 阶段这几个是**过渡端口**,G6 搬完实现后删。
    """
    import routing
    import team_tools

    from team.manager import configure_ports

    configure_ports(roster_query=team_tools.roster_query,
                    project_roster=team_tools.project_roster,
                    scoped_roster=team_tools.scoped_roster,
                    routing_surface=routing.routing_surface,
                    resource_candidates=team_tools.project_resource_candidates)
