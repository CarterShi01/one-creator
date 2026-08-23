"""Shared, business-agnostic context compilation for oc_app.

Every context-enabled domain manages its host's context through a `context`
child Role built by `make_context_role`; the compile machinery (runtime
environment, single compile entry) lives once here.  See
docs/briefs/context-as-child-role-spec-and-plan.md.
"""

from .compiler import ContextEnvironment, compile_context
from .role import ContextSpec, make_context_role

__all__ = ["ContextEnvironment", "ContextSpec", "compile_context", "make_context_role"]
