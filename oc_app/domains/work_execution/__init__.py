"""WorkExecution domain: Card/DAG runtime state, leases, and human-in-the-loop.

Provider-free compatibility modules may import its infrastructure without
loading Contexture controllers, so the Role is loaded lazily.
"""

__all__ = ["WorkExecutionRole"]


def __getattr__(name: str):
    if name == "WorkExecutionRole":
        from .controllers import WorkExecutionRole
        return WorkExecutionRole
    raise AttributeError(name)
