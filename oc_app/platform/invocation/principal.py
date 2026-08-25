"""Translate Contexture request identity into transport-neutral OC application facts.

The server binds ``contexture.current_principal()`` for exactly one tool call.
This module converts that protocol identity into the small set of application
facts that existing repositories need.  It deliberately has no environment
fallback: a public request without an authenticated principal is not founder.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from contexture import Principal, current_principal


def _strings(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return tuple(item for item in value.replace(",", " ").split() if item)
    if isinstance(value, (list, tuple, set, frozenset)):
        return tuple(str(item).strip() for item in value if str(item).strip())
    return ()


@dataclass(frozen=True, slots=True)
class Caller:
    """The request-scoped application view of a Contexture ``Principal``."""

    principal_id: str
    allowed_projects: tuple[str, ...] = ()
    founder: bool = False
    memory_project: str = ""

    @property
    def ref(self) -> str:
        return self.principal_id if self.principal_id.startswith("principal://") else f"principal://{self.principal_id}"


def caller_from_principal(principal: Principal) -> Caller:
    """Build a fail-closed caller view from an authenticated principal."""

    principal_id = str(principal.subject or principal.client_id or "").strip()
    if not principal_id:
        raise PermissionError("authenticated principal needs a subject or client_id")
    claims: Mapping[str, Any] = principal.claims
    allowed_projects = _strings(claims.get("allowed_projects") or claims.get("projects"))
    roles = set(_strings(claims.get("roles") or claims.get("role")))
    founder = (
        "founder" in principal.scopes
        or "oc:founder" in principal.scopes
        or bool(claims.get("founder"))
        or bool({"owner", "founder"} & roles)
    )
    memory_project = str(claims.get("memory_project") or "").strip()
    return Caller(principal_id=principal_id, allowed_projects=allowed_projects,
                  founder=founder, memory_project=memory_project)


def caller_from_current_principal(*, test_principal: str | None = None,
                                  test_allowed_projects: tuple[str, ...] = (),
                                  test_founder: bool = False,
                                  test_memory_project: str = "") -> Caller:
    """Return the caller for this invocation, with explicit test-only injection.

    ``test_*`` values are intentionally accepted only as constructor injection
    from isolated tests.  They are never read from deployment environment
    variables, so a missing HTTP token cannot become an implicit founder.
    """

    principal = current_principal()
    if principal is not None:
        return caller_from_principal(principal)
    value = str(test_principal or "").strip()
    if value:
        return Caller(principal_id=value, allowed_projects=tuple(test_allowed_projects),
                      founder=bool(test_founder), memory_project=test_memory_project)
    raise PermissionError("authenticated principal is required")


__all__ = ["Caller", "caller_from_current_principal", "caller_from_principal"]
