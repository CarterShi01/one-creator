"""Composition root for brain-mcp kernel ports."""

def _wire_storage_custody(memory_space):
    """Select the complete Storage graph when a root is configured.

    Presence is an all-or-nothing startup decision: no fallback reads and no
    per-store switches are installed here. ``wire(required_storage=True)`` is
    the production server gate; the optional path exists only for isolated
    library tests that inject temporary stores directly.
    """
    import _repo
    storage = _repo.storage_api()
    if not storage.configured():
        return False
    # Production must never silently land in the repository fallback once the
    # cutover variable was requested.
    storage.root(required=True)
    storage.require_activation(storage.MEMORY_WORK_SCOPE)
    storage.require_activation(storage.OC_CORE_SCOPE)
    import storage_port
    from storage.adapters.filesystem import UnsafePath
    storage_port.configure(
        storage,
        desk_factory=lambda principal, audit=None: storage.Desk(
            storage.location("desk.files", principal=principal).path,
            principal, audit=audit),
        desk_errors={
            "audit_failed": (storage.DeskAuditError,),
            "not_found": (storage.DeskNotFound,),
            "conflict": (storage.DeskConflict,),
            "quota_exceeded": (storage.DeskQuotaExceeded,),
            "invalid_request": (storage.DeskTypeError, storage.StorageLocationError,
                                UnsafePath, ValueError, TypeError),
        })
    memory_space.register_storage_locations(
        projects_root=lambda: storage.collection_path("project.memory"),
        project_memory=lambda project: storage.location(
            "project.memory", project=project).path,
        global_memory=lambda: storage.location("memory.global").path,
        work_units=lambda project: storage.collection_path(
            "work.unit", project=project),
        work_unit=lambda project, unit: storage.location(
            "work.unit", project=project, unit=unit).path,
    )
    return True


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
    import scope
    import surface
    import team_tools
    import team_drafts
    import users_store
    import workitem_dispatch
    import workitem_service

    storage_selected = _wire_storage_custody(memory_space)
    if required_storage and not storage_selected:
        raise RuntimeError(
            "OC_STORAGE_ROOT is required; Brain MCP has no legacy business-data fallback")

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
    # this is the single registration point for "who counts as an
    # external hand." Before this fix, it coexisted with a second,
    # separate call passing the same information to the run plane, each
    # writing to its own independent state — changing only one meant the
    # facade and the execution plane could give different answers for
    # the same role, and silently: one function's own awaiting-hand
    # judgment and another's active-run holder judgment would each judge
    # independently. Now the facade's registration forwards to the run
    # plane's own copy, so the call below no longer passes it a second time
    kanban_tools.register_external_executor(team_tools.external_executor)
    team_drafts.register_team_upsert(declare_api.team_upsert)
    plan_tools.register_workitem_service_factory(workitem_service.WorkItemService)
    # assignee's source of truth: execution only needs "the closed set
    # of legal role names," and shouldn't import the team domain
    # directly, per the structural invariant that domains cross
    # boundaries only through a ref. Wiring it is the composition
    # layer's job — done right here
    plan_tools.register_roster_port(team_tools.roster_role_names)
    # execution only needs "where a unit lives," and shouldn't import
    # the memory domain directly, per the same structural invariant
    import backlog_backend
    import memory_space
    backlog_backend.register_memory_space(projects=memory_space.projects,
                                          units=memory_space.units,
                                          unit_dir=memory_space.unit_dir)
    # the work domain's card mailbox shouldn't import execution directly
    # either — same reasoning, turning that implicit contract into four
    # explicit named slots.
    # write_lock must be the exact same lock object the backend uses,
    # never a new one — the card mailbox's writes and the backend's
    # writes must serialize together; each holding a separate lock is
    # the same as holding no lock at all
    import card_mailbox
    card_mailbox.register_card_backend(get_card=backlog_backend.get_card,
                                       list_cards=backlog_backend.list_cards,
                                       run_cli=backlog_backend._cli,
                                       write_lock=backlog_backend._WRITE_LOCK)
    # writing NOTES or FINDING leaves a trace, so a change-detection
    # function knows there's new content, without calling back into a
    # deliberately unimplemented comments-since cursor — once a card's
    # own commentary was replaced by the four communication edges, that
    # cursor stopped meaning anything
    import run_outbox
    card_mailbox.register_outbox(run_outbox.emit)
    # execution's run plane only needs two things — one ordering point
    # and one event stream — and shouldn't import the work domain
    # directly, same reasoning, wired as a port.
    # wired unconditionally now. An earlier comment here noted that
    # whether this path ran depended on a backend-selection switch
    # elsewhere; that switch was removed along with the backend it
    # selected between — there's no longer a second path to choose, only
    # this one
    import kanban_backlog_run
    import run_outbox
    import work_lease
    # external_executor isn't passed here — its single registration
    # point is the earlier call above, which now forwards to this same
    # internal state.
    # records replaces a periodic sync scan that had become a full no-op
    # — completion and cancellation now write Records directly at the
    # moment they finish, with no need to wait for a later translation pass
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
    cron_tools.register_cron_jobs(hermes_native.cron_jobs)
    cron_runner.register_hermes(lambda: hermes_native)

    _wire_goal_citizen()
    _wire_project_citizen()
    _wire_team_citizen()
    _wire_workitem_citizen()
    _wire_project_intent_citizen()


def wire_workitem_citizen(service=None, store=None):
    """An explicit variant of the internal citizen-wiring function: wires the
    ports onto a given service and store.

    An offline selftest needs the exact same wiring with different
    material underneath it — a temp-directory store, a fake board, fake
    receipts — never a second, separate wiring. A second wiring would
    drift, and once it drifted, the test would stop exercising the real
    production path (this was hit in practice: a fake turning out looser
    than the real thing broke two selftests this round).

    With service left unset, behavior is unchanged byte for byte —
    lazily constructing the real service.
    """
    return _wire_workitem_citizen(service=service, store=store)


def _wire_workitem_citizen(service=None, store=None):
    """Binds the workitem citizen's store and injects its ports.

    This is far heavier than the previous three citizens, and that's
    simply the truth of this domain: goal, project, and team's write
    paths are pure declaration-layer actions — read the old value, merge,
    write to disk, run a validation script. A WorkItem's accept has to
    ask Brain Execution whether the root card is done, read the artifact
    index, run the orphan gate, write a receipt, and compute a harvest
    summary.

    Those are runtime actions requiring network access, a database, or a
    filesystem — while the declaration layer's dependency surface is
    stdlib plus a YAML library only, unable to provide an implementation
    and deliberately given no default one either: failing to inject
    fails loudly.

    Only some of these ports are transitional. clock and authorities
    will narrow as migration continues; kanban, receipt, harvest, and
    artifact_index are long-term ports — Brain Execution and central
    memory are runtime concerns, and the declaration layer should never
    know their storage details, the same judgment already applied
    elsewhere to team's own routing surface.
    """
    import workitem_citizen_store
    import workitem_operations
    import workitem_service

    from workitem.manager import configure_ports
    from workitem.model import WorkItem

    # step one: the implementation of truth — the declaration layer only
    # declares the contract, and the real database is bound here (a
    # selftest passing its own store binds its own temp-directory store
    # instead, with the wiring itself unchanged)
    WorkItem.__store__.bind(workitem_citizen_store.WorkItemRows(
        store=store if store is not None else (service.store if service is not None else None)))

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
        board, card_id = service._card_parts(manifest)
        return service.kanban().cancel_subgraph(card_id, board=board)

    configure_ports(
        clock=(service.clock if service is not None else workitem_service.utc_now),
        authorities=(service.authority_provider if service is not None
                     else workitem_service.live_authorities),
        context_unit=lambda manifest, created_by: _service()._ensure_context_unit(
            manifest, created_by),
        bind_root=lambda ref: _service().bind_root(ref),
        card_done=_card_done,
        cancel_subgraph=_cancel_subgraph,
        artifact_index=lambda ref, index_ref: _validated_index(_service(), ref, index_ref),
        orphan_gate=lambda: workitem_operations._orphan_errors("workitem"),
        receipt=lambda manifest, outcome, actor, evidence: _service()._write_receipt(
            manifest, outcome, actor, evidence),
        harvest=lambda manifest: workitem_operations.harvest_summary(_service(), manifest),
        board_view=_board_view,
        retire_context=_retire_context,
    )


def wire_project_intent_citizen(store=None, id_allocator=None, ordinal_allocator=None):
    """Public test/future-adapter entrypoint for the Project Intent ports."""
    return _wire_project_intent_citizen(
        store=store, id_allocator=id_allocator, ordinal_allocator=ordinal_allocator)


def _wire_project_intent_citizen(store=None, id_allocator=None, ordinal_allocator=None):
    """Wire non-storage Project Intent ports; persistence remains deliberately absent.

    Production calls this with no adapter, so the MCP surface exists and returns
    ``project-intent-storage-unavailable`` instead of creating a temporary truth.
    The future shared Backlog/Markdown/DB migration supplies all three optional
    arguments together.
    """
    import importlib
    import workitem_service
    from project.model import Project

    module = importlib.import_module("project-intent.manager")
    ports = {
        "clock": workitem_service.utc_now,
        "project_refs": lambda: {"project://%s" % slug for slug in Project.keys()},
    }
    if id_allocator is not None:
        ports["id_allocator"] = id_allocator
    if ordinal_allocator is not None:
        ports["ordinal_allocator"] = ordinal_allocator
    module.configure_ports(store=store, **ports)


def _retire_context(manifest):
    """Retiring a work item: archives its whole context unit.

    This is the actual point where "a board genuinely disappears" gets
    delivered. Before this fix, an earlier design only stated the
    intent, with no implementation behind it — so after closing a work
    item, its unit directory stayed exactly where it was, board listing
    still found it, and the new backend inherited the exact wound it was
    supposed to cure (the old backend had no primitive for deleting a
    board, so a dead board never went away).

    The ref-lookup path is symmetric byte for byte with the function
    that creates the context unit in the first place, reading the same
    manifest field and accepting only the same ref scheme.

    A work item with no unit isn't an error, returning skipped instead —
    a work item that never created a context unit closes normally all
    the same.
    """
    import memory_space

    root_ref = str(((manifest or {}).get("context") or {}).get("root_ref") or "")
    if not root_ref.startswith("work://"):
        return {"ok": True, "skipped": "not a work:// unit: %s" % (root_ref or "(空)")}
    parsed = memory_space.parse_work_ref(root_ref)
    if parsed is None:
        return {"ok": False, "error": "bad context root_ref: %s" % root_ref}
    project, unit, _ = parsed
    return memory_space.archive_unit(project, unit)


def _board_view(project):
    """The implementation behind a "my boards" ref — reads Brain Execution's
    own runtime state.

    Stays in brain-mcp rather than becoming a citizen, since it reads
    the kanban system, not OC's declared data — execution is not a
    first-class citizen, it's an adapter on the control-plane tier.
    """
    import board_resources
    return board_resources.read("board://%s/mine" % project)


def _validated_index(service, workitem_ref, artifact_index_ref):
    """Reads the artifact index and runs its own schema gate.

    Shape validation stays here rather than in the manager, since its
    error module requires a schema-validation library the declaration
    layer's stdlib-plus-YAML dependency surface doesn't have. The
    manager only judges whether it points back to this WorkItem — a
    domain judgment; whether it's a legitimate artifact index at all is
    the contract layer's job.
    """
    index = service.artifact_loader(artifact_index_ref)
    errors = service.contract.artifact_index_errors(index)
    if errors:
        from workitem_errors import WorkItemValidationError
        raise WorkItemValidationError("; ".join(errors))
    return index


def _wire_goal_citizen():
    """Injects the ports the goal citizen needs.

    Only egress remains: trimming on the way out, a constructive
    allowlist for both area and goal records, is a cross-cutting
    security boundary belonging to brain-mcp, not to any single citizen
    — so it's a long-term port, not a transitional one.

    An earlier group of legacy ports was removed once its implementation
    moved into the citizen's own manager module.
    """
    import egress

    from goal.manager import configure_ports

    configure_ports(area_record=egress.area_record, goal_record=egress.goal_record)


def _wire_project_citizen():
    """Injects the ports the project citizen needs.

    Only egress — trimming on the way out, a constructive allowlist plus
    field-stripping by visibility, is a cross-cutting security boundary
    belonging to brain-mcp, not to any single citizen. The same reasoning
    as goal above.
    """
    import project_resources

    from project.manager import configure_ports

    configure_ports(project_record=project_resources._project_record)


def _wire_team_citizen():
    """Injects the ports the team citizen needs.

    Unlike goal and project, more than just egress is injected here.
    Team's own read-side logic — project narrowing, selector narrowing,
    routing-surface rendering, candidate-resource matching — still lives
    outside the citizen layer today, while the declaration layer only
    permits stdlib, YAML, and domain-layer dependencies. So these are
    transitional ports for now, to be removed once that implementation
    finishes migrating in.
    """
    import routing
    import team_tools

    from team.manager import configure_ports

    configure_ports(roster_query=team_tools.roster_query,
                    project_roster=team_tools.project_roster,
                    scoped_roster=team_tools.scoped_roster,
                    routing_surface=routing.routing_surface,
                    resource_candidates=team_tools.project_resource_candidates)
