"""Account OAuth grants are PKCE/resource-bound, digest-only and rotating."""

from __future__ import annotations

import base64
import hashlib
import json
import tempfile
from pathlib import Path

from oc_app.modules.account.adapters import credentials, oauth, users
from oc_app.tests.account_sql_fixture import account_store, bind


RESOURCE = "https://oc.example.test/mcp"
VERIFIER = "a" * 43
CHALLENGE = base64.urlsafe_b64encode(
    hashlib.sha256(VERIFIER.encode()).digest()
).rstrip(b"=").decode()


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-oauth-") as directory, bind(
        account_store(Path(directory) / "oc.db")
    ) as store:
        assert users.ensure_owner("alice")["ok"]
        try:
            oauth.register_client(
                client_name="bad", redirect_uris=["http://remote.example/callback"]
            )
        except ValueError as error:
            assert str(error) == "invalid_redirect_uri"
        else:
            raise AssertionError("non-loopback HTTP redirect accepted")

        client = oauth.register_client(
            client_name="Desktop Agent",
            redirect_uris=["http://127.0.0.1:49152/callback"],
        )
        assert client["token_endpoint_auth_method"] == "none"
        assert "client_secret" not in client
        grant = oauth.authorize(
            client_id=client["client_id"], owner="alice",
            redirect_uri=client["redirect_uris"][0], scopes=["oc:mcp"],
            resource=RESOURCE, code_challenge=CHALLENGE,
        )
        durable = json.dumps({
            "codes": store.rows("oc_account_oauth_code"),
            "credentials": store.rows("oc_account_credential"),
        })
        assert grant["code"] not in durable
        other_client = oauth.register_client(
            client_name="Other Desktop Agent",
            redirect_uris=[client["redirect_uris"][0]],
        )
        for wrong_client, wrong_resource in (
            (other_client["client_id"], RESOURCE),
            (client["client_id"], RESOURCE + "/other"),
        ):
            try:
                oauth.exchange_code(
                    code=grant["code"], client_id=wrong_client,
                    redirect_uri=client["redirect_uris"][0], code_verifier=VERIFIER,
                    resource=wrong_resource,
                )
            except ValueError as error:
                assert str(error) == "invalid_grant"
            else:
                raise AssertionError("authorization grant crossed client/resource boundary")
        try:
            oauth.exchange_code(
                code=grant["code"], client_id=client["client_id"],
                redirect_uri=client["redirect_uris"][0], code_verifier="b" * 43,
                resource=RESOURCE,
            )
        except ValueError as error:
            assert str(error) == "invalid_grant"
        else:
            raise AssertionError("wrong PKCE verifier accepted")

        tokens = oauth.exchange_code(
            code=grant["code"], client_id=client["client_id"],
            redirect_uri=client["redirect_uris"][0], code_verifier=VERIFIER,
            resource=RESOURCE,
        )
        principal = credentials.verify(tokens["access_token"], expected_resource=RESOURCE)
        assert principal and principal.subject == "alice"
        assert principal.client_id == client["client_id"]
        assert principal.scopes == frozenset({"oc:mcp"})
        assert principal.claims["credential_kind"] == "oauth_mcp"
        assert principal.claims["hand"] == "Desktop Agent"
        assert not principal.claims["hand"].startswith("oauth-")
        assert oauth.rename_client(
            client["client_id"], owner="alice", name="Writing Agent"
        )["ok"]
        renamed = credentials.verify(tokens["access_token"], expected_resource=RESOURCE)
        assert renamed and renamed.claims["hand"] == "Writing Agent"
        assert credentials.verify(tokens["access_token"], expected_resource=RESOURCE + "/other") is None
        persisted = json.dumps({
            "credentials": store.rows("oc_account_credential"),
            "refresh": store.rows("oc_account_oauth_refresh"),
        })
        assert tokens["access_token"] not in persisted
        assert tokens["refresh_token"] not in persisted
        try:
            oauth.exchange_code(
                code=grant["code"], client_id=client["client_id"],
                redirect_uri=client["redirect_uris"][0], code_verifier=VERIFIER,
                resource=RESOURCE,
            )
        except ValueError as error:
            assert str(error) == "invalid_grant"
        else:
            raise AssertionError("authorization code replayed")

        rotated = oauth.exchange_refresh(
            refresh_token=tokens["refresh_token"], client_id=client["client_id"],
            scopes=[], resource=RESOURCE,
        )
        assert rotated["refresh_token"] != tokens["refresh_token"]
        assert credentials.verify(tokens["access_token"], expected_resource=RESOURCE) is None
        assert credentials.verify(rotated["access_token"], expected_resource=RESOURCE)
        try:
            oauth.exchange_refresh(
                refresh_token=tokens["refresh_token"], client_id=client["client_id"],
                scopes=[], resource=RESOURCE,
            )
        except ValueError as error:
            assert str(error) == "invalid_grant"
        else:
            raise AssertionError("rotated refresh token replayed")

        oauth.revoke_token(rotated["access_token"])
        assert credentials.verify(rotated["access_token"], expected_resource=RESOURCE) is None
        try:
            oauth.exchange_refresh(
                refresh_token=rotated["refresh_token"], client_id=client["client_id"],
                scopes=[], resource=RESOURCE,
            )
        except ValueError as error:
            assert str(error) == "invalid_grant"
        else:
            raise AssertionError("refresh survived access-token revocation")

        next_grant = oauth.authorize(
            client_id=client["client_id"], owner="alice",
            redirect_uri=client["redirect_uris"][0], scopes=["oc:mcp"],
            resource=RESOURCE, code_challenge=CHALLENGE,
        )
        next_tokens = oauth.exchange_code(
            code=next_grant["code"], client_id=client["client_id"],
            redirect_uri=client["redirect_uris"][0], code_verifier=VERIFIER,
            resource=RESOURCE,
        )
        assert credentials.verify(next_tokens["access_token"], expected_resource=RESOURCE)
        assert users.revoke_sessions("alice")["ok"]
        assert credentials.verify(next_tokens["access_token"], expected_resource=RESOURCE) is None
        try:
            oauth.exchange_refresh(
                refresh_token=next_tokens["refresh_token"],
                client_id=client["client_id"], scopes=[], resource=RESOURCE,
            )
        except ValueError as error:
            assert str(error) == "invalid_grant"
        else:
            raise AssertionError("refresh survived Account session revocation")

    print("Account OAuth: DCR, PKCE, audience binding, rotation and revocation pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
