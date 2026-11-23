"""Automation: one module, components ``inbox``, ``router``, ``delivery``, ``sources`` and ``reports``
behind one facade.

Other modules import only ``automation.api`` (the ``MessageSink`` producer
port); the composition root builds the module with ``automation.assembly``.
"""

from .api import AutomationModule, MessageConflict, MessageSink

__all__ = ["AutomationModule", "MessageConflict", "MessageSink"]
