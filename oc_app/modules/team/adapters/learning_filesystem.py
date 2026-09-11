"""Compatibility import; SQL transaction replaces all file mechanics."""
from .sql_state import SqlLearningRepository as LearningRepository


__all__ = ["LearningRepository"]
