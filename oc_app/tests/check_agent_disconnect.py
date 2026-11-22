"""One OAuth-connected Agent can be renamed or disconnected on its own (06-F3 / CN-N3, 02-21).

- Disconnect revokes that client's access and refresh tokens, retires the client
  and drops its Work presence; another Agent and the Account epoch are untouched.
- Rename sets the name the roster shows; an empty name goes back to the
  client's registered name. Both are person-only HTTP routes.
"""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from contexture import Principal
from contexture.core.principal import bound

from oc_app.modules.account.adapters import credentials, oauth, users
from oc_app.tests.account_sql_fixture import account_store, bind
from oc_app.tests.content_fixture import content_fixture

RESOURCE = "https://oc.test/mcp"
REDIRECT = "http://127.0.0.1:9/callback"
VERIFIER = "v" * 43
PERSON = Principal(subject="alice", claims={"credential_kind": "account_session"})


def _connect(api, name: str) -> tuple[str, dict]:
    client = api.register_client(client_name=name, redirect_uris=[REDIRECT])["client_id"]
    code = api.authorize(client_id=client, owner="alice", redirect_uri=REDIRECT, scopes=["oc:mcp"],
                         resource=RESOURCE, code_challenge=oauth._challenge(VERIFIER))["code"]
    tokens = api.exchange_code(code=code, client_id=client, redirect_uri=REDIRECT,
                               code_verifier=VERIFIER, resource=RESOURCE)
    return client, tokens


async def _post(account, path: str, body: dict, principal: Principal = PERSON) -> tuple[int, dict]:
    sent: list[dict] = []
    payload = json.dumps(body).encode()

    async def receive():
        return {"type": "http.request", "body": payload, "more_body": False}

    async def send(message):
        sent.append(message)

    async def authenticate(_request):
        return principal

    account.authenticate = authenticate
    await account({"type": "http", "method": "POST", "path": path, "headers": [],
                   "query_string": b""}, receive, send)
    raw = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return sent[0]["status"], json.loads(raw or b"{}")


async def check() -> None:
    with (tempfile.TemporaryDirectory(prefix="oc-agent-disconnect-") as directory,
          content_fixture(directory) as content):
        path = Path(directory) / "object.db"
        store = account_store(path)
        with bind(store):
            users.ensure_owner("alice")
        environment = {**content.environment, "OC_RUNTIME_PROFILE": "personal",
                       "OC_ACCOUNT_SESSION_SECRET": "agent-disconnect-secret-32-bytes!!",
                       "OC_MESSAGE_RECIPIENT_REF": "principal://alice"}
        with patch.dict(os.environ, environment, clear=False), bind(store):
            from oc_app.bootstrap.services import ApplicationServices
            from oc_app.http_api.account import AccountHttpApplication

            services = ApplicationServices(goal_db_path=path, storage_root=directory,
                                           principal="alice", founder=True)
            api = services.account_oauth
            claude, claude_tokens = _connect(api, "Claude Code")
            codex, codex_tokens = _connect(api, "Codex")
            leases = services.work_lease_api
            for client in (claude, codex):
                with bound(Principal(subject="alice", client_id=client,
                                     claims={"credential_kind": "oauth_mcp"})):
                    leases.register_agent("claude" if client == claude else "codex")
            account = AccountHttpApplication(None, services.account_api)

            with bound(PERSON):
                roster = {row["client_id"]: row for row in leases.dispatch_status()["agents"]}
                assert set(roster) == {claude, codex}, roster

                # Rename: the roster shows the person's name; empty restores the registered one.
                status, body = await _post(account, "/v1/account/agents/rename",
                                           {"client_id": claude, "name": "  笔记本上的 Claude "})
                assert status == 200 and body["label"] == "笔记本上的 Claude", body
                roster = {row["client_id"]: row for row in leases.dispatch_status()["agents"]}
                assert roster[claude]["label"] == "笔记本上的 Claude", roster[claude]
                status, body = await _post(account, "/v1/account/agents/rename",
                                           {"client_id": claude, "name": ""})
                assert status == 200 and body["label"] == "Claude Code", body
                status, body = await _post(account, "/v1/account/agents/rename",
                                           {"client_id": "oc_unknown", "name": "x"})
                assert status == 404, body

                # An Agent cannot disconnect itself or others: person only.
                agent = Principal(subject="alice", client_id=codex,
                                  claims={"credential_kind": "oauth_mcp"})
                status, _ = await _post(account, "/v1/account/agents/disconnect",
                                        {"client_id": claude}, agent)
                assert status == 403

                epoch = users.get("alice")["session_epoch"]
                status, body = await _post(account, "/v1/account/agents/disconnect",
                                           {"client_id": claude})
                assert status == 200 and body["revoked_access"] >= 1, body

            assert credentials.verify(claude_tokens["access_token"], expected_resource=RESOURCE) is None
            try:
                api.exchange_refresh(refresh_token=claude_tokens["refresh_token"], client_id=claude,
                                     scopes=[], resource=RESOURCE)
            except ValueError:
                pass
            else:
                raise AssertionError("a disconnected Agent renewed its access")
            assert api.get_client(claude) is None, "the disconnected client is retired"
            # The other Agent, and the person's sessions, keep working.
            assert credentials.verify(codex_tokens["access_token"], expected_resource=RESOURCE)
            renewed = api.exchange_refresh(refresh_token=codex_tokens["refresh_token"], client_id=codex,
                                           scopes=[], resource=RESOURCE)
            assert renewed["access_token"]
            assert users.get("alice")["session_epoch"] == epoch
            with bound(PERSON):
                roster = {row["client_id"] for row in leases.dispatch_status()["agents"]}
                assert roster == {codex}, roster
                assert not [row for row in leases.repository.presences("alice")
                            if row.get("client_id") == claude], "presence rows are dropped"
                # Disconnecting again is harmless (idempotent), never a 404.
                status, body = await _post(account, "/v1/account/agents/disconnect", {"client_id": claude})
                assert status == 200 and body["revoked_access"] == 0, body


def main() -> int:
    asyncio.run(check())
    print("Agent disconnect and rename: per-client revocation, roster name and presence pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
