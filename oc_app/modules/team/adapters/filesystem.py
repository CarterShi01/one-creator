"""Compatibility name; explicit SQL factory required, no JSON fallback."""
from .sql_state import SqlDraftRepository as JsonDraftRepository


__all__ = ["JsonDraftRepository"]
