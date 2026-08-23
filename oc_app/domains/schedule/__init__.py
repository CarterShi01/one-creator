"""Schedule domain: OC job semantics over an external scheduler provider."""

__all__ = ["ScheduleRole"]


def __getattr__(name: str):
    if name == "ScheduleRole":
        from .controllers import ScheduleRole
        return ScheduleRole
    raise AttributeError(name)
