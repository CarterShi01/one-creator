"""WorkItem responsibility boundary with lazy controller loading."""

__all__ = ["WorkItemRole"]


def __getattr__(name: str):
    if name == "WorkItemRole":
        from .controllers.role import WorkItemRole
        return WorkItemRole
    raise AttributeError(name)
