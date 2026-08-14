"""First-class federated Notebook authority."""

from .api import manager
from .manager import NotebookManager, NotebookNotFound, NotebookUnavailable
from .model import notebook_ref, parse_notebook_ref

__all__ = ["NotebookManager", "NotebookNotFound", "NotebookUnavailable",
           "manager", "notebook_ref", "parse_notebook_ref"]
