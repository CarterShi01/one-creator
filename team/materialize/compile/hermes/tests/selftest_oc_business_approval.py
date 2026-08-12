#!/usr/bin/env python3
"""Offline contract tests for the oc-cockpit native business-write gate."""

import importlib.util
import json
import pathlib
import sys
import threading

import yaml


PLUGIN = pathlib.Path(__file__).parents[1] / "plugins" / "oc-business-approval" / "__init__.py"
spec = importlib.util.spec_from_file_location("oc_business_approval", PLUGIN)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

# The plugin mutation set must follow the actual roster allow-list and domain catalog.
# Otherwise adding one write tool would silently create an unapproved bypass.
REPO = PLUGIN.parents[6]
sys.path.insert(0, str(REPO / "team" / "materialize" / "model"))
import roster_resolver as rres  # noqa: E402
sys.path.insert(0, str(REPO / "brain-mcp"))
import _paths  # noqa: F401,E402
import persona as persona_policy  # noqa: E402

roster = yaml.safe_load((REPO / "team" / "core" / "roster.yaml").read_text(encoding="utf-8"))
role = next(item for item in roster["roles"] if item["name"] == "oc-cockpit")
allowed = set(rres.resolve_mcp_allow(role, roster)["brain-mcp"])
catalog = json.loads((REPO / ".gen" / "domain-capabilities.v1.json").read_text(encoding="utf-8"))
known_mutations = set((catalog.get("indexes") or {}).get("mutations_by_name") or {})
legacy_mutations = (set(persona_policy.CRON_WRITE) | set(persona_policy.BOARD_WRITES)
                    | set(persona_policy.BOARD_WRITE_ALIASES.values()))
assert module.MUTATIONS == allowed & (known_mutations | legacy_mutations)


class FakeApproval:
    def __init__(self, choice="once", callback=True):
        self.choice = choice
        self._lock = threading.Lock()
        self._gateway_notify_cbs = {"session-1": lambda _data: None} if callback else {}
        self._permanent_approved = set()
        self.session = set()
        self.requests = []

    def get_current_session_key(self, default=""):
        return "session-1"

    def is_approved(self, _session, pattern):
        return pattern in self.session or pattern in self._permanent_approved

    def _await_gateway_decision(self, session, callback, data, surface=""):
        self.requests.append((session, callback, data, surface))
        return {"resolved": True, "choice": self.choice}

    def approve_session(self, _session, pattern):
        self.session.add(pattern)

    def approve_permanent(self, pattern):
        self._permanent_approved.add(pattern)

    def save_permanent_allowlist(self, _patterns):
        return None


def call(fake, tool, args=None):
    module._approval_module = lambda: fake
    return module._on_pre_tool_call(tool, args or {})


assert call(FakeApproval(), "mcp_brain_mcp_cron_get") is None
assert call(FakeApproval(), "terminal", {"command": "rm nothing"}) is None

denied = FakeApproval(choice="deny")
result = call(denied, "mcp_brain_mcp_cron_create", {"name": "daily"})
assert result["action"] == "block" and len(denied.requests) == 1

once = FakeApproval(choice="once")
assert call(once, "mcp_brain_mcp_workitem_create", {"title": "x"}) is None
assert once.requests[0][3] == "oc-cockpit-business"

session = FakeApproval(choice="session")
assert call(session, "mcp_brain_mcp_goal_upsert", {"slug": "g"}) is None
assert call(session, "mcp_brain_mcp_goal_upsert", {"slug": "g2"}) is None
assert len(session.requests) == 1

always = FakeApproval(choice="always")
assert call(always, "mcp_brain_mcp_project_upsert", {"token": "never-show"}) is None
payload = always.requests[0][2]["command"]
assert "never-show" not in payload and "<redacted>" in payload
assert "oc-business-write:project_upsert" in always._permanent_approved

missing = call(FakeApproval(callback=False), "mcp_brain_mcp_cron_delete", {"job_id": "j"})
assert missing["action"] == "block"

print("PASS oc-business-approval: read bypass · write approve/deny · session/always · redaction · fail closed")
