"""Composition root for brain-mcp kernel ports."""


def wire():
    import cron_runner
    import cron_tools
    import declare
    import hermes_native
    import home
    import kanban_tools
    import memory_center
    import memory_space
    import memory_tools
    import plan_tools
    import projects_registry
    import project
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
    project.register_board_ports(
        exists=kanban_tools.board_known,
        known=kanban_tools.known_boards,
    )
    memory_tools.register_projects(
        memory_path=projects_registry.memory_path,
        root=projects_registry.root,
        list_all=projects_registry.list_all,
    )
    memory_center.register_project_members(projects_registry.members_of)
    resource_tools.register_project_dir(projects_registry.project_dir)
    workitem_dispatch.register_project_members(projects_registry.members_of)
    workitem_dispatch.register_role_executor(team_tools.role_executor)
    kanban_tools.register_role_executor(team_tools.role_executor)
    team_drafts.register_team_upsert(declare.team_upsert)
    plan_tools.register_workitem_service_factory(workitem_service.WorkItemService)
    workitem_service.register_kanban_factory(lambda: kanban_tools)
    workitem_service.register_record_append(records_tools.append)
    workitem_service.register_memory_ports(
        parse_work_ref=memory_space.parse_work_ref,
        resolve=memory_space.resolve,
        create_unit=memory_center.create_unit,
    )
    workitem_service.register_project_read(projects_registry.read)
    cron_tools.register_cron_jobs(hermes_native.cron_jobs)
    cron_runner.register_hermes(lambda: hermes_native)
