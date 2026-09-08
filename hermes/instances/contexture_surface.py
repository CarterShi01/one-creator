"""Shared profile contract for Hermes clients of the OC Contexture surface."""

from __future__ import annotations


_GATEWAY = frozenset({
    "contexture_discover",
    "contexture_inspect",
    "contexture_open",
    "contexture_invoke_read_only",
    "contexture_invoke",
})


def validate_contexture_surface(
    declaration: object,
    *,
    selection: str,
    instance: str,
) -> None:
    """Require a stateless client whose surface boundary is owned by Contexture."""

    if not isinstance(declaration, dict):
        raise RuntimeError(f"{instance} Hermes requires the oc-app MCP declaration")
    if declaration.get("protocol") != "stateless":
        raise RuntimeError(f"{instance} Hermes requires stateless OC MCP requests")
    headers = declaration.get("headers")
    if not isinstance(headers, dict) or headers.get("Contexture-Select") != selection:
        raise RuntimeError(
            f"{instance} Hermes Contexture-Select must be exactly {selection!r}"
        )
    tools = declaration.get("tools")
    if (
        not isinstance(tools, dict)
        or set(tools.get("include") or ()) != _GATEWAY
        or tools.get("resources") is not False
        or tools.get("prompts") is not False
    ):
        raise RuntimeError(
            f"{instance} Hermes requires all five Contexture gateway tools "
            "with MCP Prompts and Resources disabled"
        )


__all__ = ["validate_contexture_surface"]
