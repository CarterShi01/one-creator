#!/usr/bin/env python3
"""An Agent connection reaches Automation as an Agent, not as the person.

Contexture hands claims over as a read-only mapping; the composition root once
read them only as a ``dict``, so every Agent looked like the person and no
router Tool ever answered a real Agent (found 2026-11-24 with a real resident
Agent, oc_app/tests/real_router_chain.py).
"""

from types import SimpleNamespace

from contexture import Principal
from contexture.core.principal import bound

from oc_app.bootstrap.services import ApplicationServices
from oc_app.modules.automation.router.api import AutomationActor


def main() -> None:
    fake = SimpleNamespace(caller=lambda: SimpleNamespace(principal_id="alice"),
                           _credential_facts=ApplicationServices._credential_facts)
    resolve = ApplicationServices._automation_actor(fake, AutomationActor)
    agent = Principal(subject="alice", client_id="oc-hand-muse",
                      claims={"credential_kind": "hand", "hand": "muse"})
    assert not isinstance(agent.claims, dict)  # the shape that hid the bug
    with bound(agent):
        actor = resolve()
    assert (actor.kind, actor.client_id, actor.label) == ("agent", "oc-hand-muse", "muse"), actor
    person = Principal(subject="alice", client_id="", claims={"credential_kind": "account_session"})
    with bound(person):
        assert resolve().kind == "person"
    print("Automation actor from frozen claims: PASS")


if __name__ == "__main__":
    main()
