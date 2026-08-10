"""Composition root for brain-mcp kernel ports."""


def wire():
    import cron_runner
    import cron_tools
    import declare_api
    import hermes_native
    import home
    import kanban_tools
    import memory_center
    import memory_space
    import memory_tools
    import plan_tools
    import projects_registry
    import project_scope
    import records_tools
    import resource_tools
    import scope
    import surface
    import team_tools
    import team_drafts
    import users_store
    import workitem_dispatch
    import workitem_service

    scope.register("can_see", workitem_dispatch.can_see)
    surface.register_active_ids(users_store.active_ids)
    home.register_user_id_matcher(users_store.USER_ID.match)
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
    workitem_dispatch.register_role_executor(team_tools.role_executor)
    kanban_tools.register_role_executor(team_tools.role_executor)
    team_drafts.register_team_upsert(declare_api.team_upsert)
    plan_tools.register_workitem_service_factory(workitem_service.WorkItemService)
    workitem_service.configure_ports(
        kanban_factory=lambda: kanban_tools,
        record_append=records_tools.append,
        memory_parse_work_ref=memory_space.parse_work_ref,
        memory_resolve=memory_space.resolve,
        memory_create_unit=memory_center.create_unit,
        project_read=projects_registry.read,
    )
    cron_tools.register_cron_jobs(hermes_native.cron_jobs)
    cron_runner.register_hermes(lambda: hermes_native)

    _wire_goal_citizen()
    _wire_project_citizen()
    _wire_team_citizen()


def _wire_goal_citizen():
    """goal 公民对象化的端口注入(ADR 0103)。

    只剩 egress:出境裁剪(`area_record` / `goal_record` 的构造式白名单)是
    brain-mcp 的**横切安全边界**,不属任何单一公民,所以它是长期端口不是过渡件。

    (G3–G5 那组 legacy 端口已随实现搬进 `goal/manager.py` 而删除。)
    """
    import egress

    from goal.manager import configure_ports

    configure_ports(area_record=egress.area_record, goal_record=egress.goal_record)


def _wire_project_citizen():
    """project 公民的端口注入(ADR 0103 A2)。

    只有 egress —— 出境裁剪(`_project_record` 的构造式白名单 + 按 visibility 抹字段)
    是 brain-mcp 的横切安全边界,不属任何单一公民。同 goal 那次。
    """
    import project_resources

    from project.manager import configure_ports

    configure_ports(project_record=project_resources._project_record)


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
