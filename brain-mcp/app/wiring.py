"""Composition root for brain-mcp kernel ports."""


def wire():
    import home
    import scope
    import surface
    import users_store
    import workitem_dispatch

    scope.register("can_see", workitem_dispatch.can_see)
    surface.register_active_ids(users_store.active_ids)
    home.register_user_id_matcher(users_store.USER_ID.match)
