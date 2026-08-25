"""Persistence primitives; business repositories remain module-owned ports."""

from .unit_of_work import Transaction, UnitOfWork
from .atomic_file import file_lock, write_text

__all__ = ["Transaction", "UnitOfWork", "file_lock", "write_text"]
