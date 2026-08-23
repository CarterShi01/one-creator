"""Account domain: platform users, admission credentials, and account policy."""

__all__ = ["AccountRole"]


def __getattr__(name: str):
    if name == "AccountRole":
        from .controllers import AccountRole
        return AccountRole
    raise AttributeError(name)
