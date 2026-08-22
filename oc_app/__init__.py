"""one-creator's Contexture business application.

Importing this package declares no database connection and builds no controller
tree.  ``app`` is loaded lazily by Contexture's runner.
"""

__all__ = ["app"]


def __getattr__(name: str):
    """Load the composition root only when a host explicitly asks for it.

    Domain CLIs import a narrow model/use-case slice and must not thereby load
    all persistence adapters (or require a Storage mount) merely because Python
    first initializes the ``oc_app`` package.
    """
    if name == "app":
        from .app import app
        return app
    raise AttributeError(name)
