"""Contract checks for the Team-only OC MCP scope."""

from hermes.instances.team.tool_scope_hook import decision


def payload(tool: str, ref: str | None = None) -> dict:
    value = {"tool_name": tool, "tool_input": {}}
    if ref is not None:
        value["tool_input"]["ref"] = ref
    return value


assert decision(payload("web_search", "project")) is None
assert decision(payload("mcp__oc_app__contexture_open", "team")) is None
assert decision(payload("mcp__oc_app__contexture_open", "team/ops")) is None
assert decision(payload("mcp__oc_app__contexture_invoke",
                        "team/ops/discover/get-acquisition")) is None
assert decision(payload("mcp_oc_app_contexture_invoke_read_only",
                        "team/ops/discover/get-acquisition")) is None
assert decision(payload("mcp__oc_app__contexture_open", "project"))["action"] == "block"
assert decision(payload("mcp__oc_app__contexture_discover"))["action"] == "block"
assert decision(payload("mcp__oc_app__list_prompts"))["action"] == "block"
assert decision(payload("mcp__oc_app__contexture_invoke"))["action"] == "block"

print("Team Hermes OC MCP scope: only team and team/ops refs pass")
