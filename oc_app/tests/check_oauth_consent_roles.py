#!/usr/bin/env python3
"""The consent page asks which Agent this is and whether it works or keeps watch."""

import asyncio

from oc_app.http_api.oauth import OAuthHttpApplication


class Consent:
    def __init__(self) -> None:
        self.bound: list[tuple] = []

    def consent_choices(self, owner, client_name):
        return {"agents": [{"id": "openclaw", "name": "OpenClaw"}, {"id": "claude", "name": "Claude Code"}],
                "agent": "openclaw", "router_preselected": True, "current_router": "Hermes"}

    def bind_at_consent(self, owner, client_id, client_name, agent, role):
        self.bound.append((owner, client_id, client_name, agent, role))
        return {"ok": True}


class Store:
    def __init__(self) -> None:
        self.kinds: dict[str, str] = {}

    def set_client_agent(self, client_id, *, agent):
        self.kinds[client_id] = agent


def main() -> None:
    consent, store = Consent(), Store()
    app = OAuthHttpApplication(authenticate=None, store=store, issuer="https://oc.test",
                               resource="https://oc.test/mcp", consent=consent)
    sent: list[dict] = []

    async def send(event):
        sent.append(event)

    params = {"client_id": "oc_x", "redirect_uri": "http://127.0.0.1:9/cb", "state": "s",
              "agent_kind": "stale", "role": "stale"}
    asyncio.run(app._consent(send, params, "OpenClaw Gateway",
                             consent.consent_choices("u", "OpenClaw Gateway")))
    page = b"".join(event.get("body", b"") for event in sent).decode()
    assert '<option value="openclaw" selected>OpenClaw</option>' in page, page
    assert 'value="router" checked' in page and "会替换现在的中控 Hermes" in page
    assert "打不开你的项目和资料" in page and "<script" not in page
    # Stale role fields from the query are not echoed back as hidden inputs.
    assert 'name="role" value="stale"' not in page and 'name="agent_kind" value="stale"' not in page

    app._remember_choice("u", {"client_id": "oc_x", "agent_kind": "openclaw", "role": "router"},
                         {"client_name": "OpenClaw Gateway"})
    assert store.kinds == {"oc_x": "openclaw"}
    assert consent.bound == [("u", "oc_x", "OpenClaw Gateway", "openclaw", "router")]
    app._remember_choice("u", {"client_id": "oc_y", "agent_kind": "other", "role": "work"},
                         {"client_name": "Something"})
    assert "oc_y" not in store.kinds and consent.bound[-1][3:] == ("", "work")

    # Without hooks the page is the plain allow / deny page.
    plain = OAuthHttpApplication(authenticate=None, store=store, issuer="https://oc.test",
                                 resource="https://oc.test/mcp")
    sent.clear()
    asyncio.run(plain._consent(send, {"client_id": "oc_x", "redirect_uri": "http://127.0.0.1:9/cb"},
                               "X", plain._choices("u", {})))
    assert "让它做什么" not in b"".join(event.get("body", b"") for event in sent).decode()
    print("OAuth consent roles: PASS")


if __name__ == "__main__":
    main()
