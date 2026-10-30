from .filesystem import FileScheduleOwnership
from . import jobs, ownership, run_now

__all__ = ["FileScheduleOwnership", "HermesScheduleProvider", "jobs", "ownership", "run_now"]


def __getattr__(name: str):
    if name == "HermesScheduleProvider":
        from .hermes import HermesScheduleProvider
        return HermesScheduleProvider
    raise AttributeError(name)
