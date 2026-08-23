"""Team domain package.

Declaration readers are intentionally importable by Distribution without the
Contexture runtime.  The controller is loaded lazily only by application
composition or a controller test.
"""

__all__ = ["TeamRole"]


def __getattr__(name: str):
    if name == "TeamRole":
        from .controllers import TeamRole
        return TeamRole
    raise AttributeError(name)
