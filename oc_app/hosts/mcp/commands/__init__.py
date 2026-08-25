"""MCP's user-controlled command navigation, as Contexture Skills + Prompts.

Migrated from the retired ``distribution/entrypoints`` so the command
declaration lives with the application and is served live over MCP's prompt
plane, not statically installed by the distributor.
"""

from .declarations import COMMANDS, PROMPTS
from .role import CommandsRole

__all__ = ["COMMANDS", "PROMPTS", "CommandsRole"]
