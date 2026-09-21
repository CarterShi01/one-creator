"""Shared bindings for the existing curated Team Tool adapters."""

from __future__ import annotations

from .binding import McpBinding

# These adapters are shared by several profiles.  Their Tool ownership remains
# explicit in those profiles; these declarations only give the handwritten
# wrappers one centrally managed runtime transport.
CURATED_BINDINGS = (
    McpBinding(
        binding_id="context7",
        target="context7",
        route="/bindings/context7",
        contract="oc_app/capabilities/team/external_mcp/contracts/context7.json",
        exposure="curated",
        role_ref="team",
    ),
    McpBinding(
        binding_id="playwright",
        target="playwright",
        route="/bindings/playwright",
        contract="oc_app/capabilities/team/external_mcp/contracts/playwright.json",
        exposure="curated",
        role_ref="team",
    ),
    McpBinding(
        binding_id="github-mcp",
        target="github-mcp",
        route="/bindings/github-mcp",
        contract="oc_app/capabilities/team/external_mcp/contracts/github-mcp.json",
        exposure="curated",
        role_ref="team",
    ),
)


__all__ = ["CURATED_BINDINGS"]
