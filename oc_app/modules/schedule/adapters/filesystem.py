"""Import compatibility only: factory is mandatory, no filesystem authority."""
from .ownership import SqlScheduleOwnership

FileScheduleOwnership = SqlScheduleOwnership


__all__ = ["FileScheduleOwnership"]
