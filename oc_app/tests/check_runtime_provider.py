"""Contract checks for the provider-neutral Omnigent read plane."""

from __future__ import annotations

import json
import hashlib
import os
from pathlib import Path
import tempfile
from unittest.mock import patch
from urllib.error import URLError

from oc_app.modules.runtime_session.adapters import OmnigentRuntimeProvider
from oc_app.modules.runtime_session.adapters.agent_spec import (
    AgentSpecRequest, compile_agent_spec,
)
from oc_app.modules.runtime_session.adapters import omnigent as omnigent_adapter
from oc_app.modules.runtime_session.application import RuntimeActor, RuntimeApplication
from oc_app.modules.runtime_session.domain import (
    RuntimeChanges, RuntimeCreateIntent, RuntimeProviderUnavailable, RuntimeSessionQuery,
)

NOW = "2026-08-29T12:00:00Z"


class FakeTransport:
    def __init__(self, routes: dict[str, object]) -> None:
        self.routes = routes
        self.calls: list[tuple[str, str, dict[str, str], float]] = []

    def __call__(self, method: str, url: str, headers: dict[str, str], timeout: float):
        self.calls.append((method, url, headers, timeout))
        path = "/" + url.split("/", 3)[3]
        path_without_query = path.split("?", 1)[0]
        value = self.routes.get(path_without_query)
        if isinstance(value, Exception):
            raise value
        if value is None:
            return 404, b"{}"
        return 200, json.dumps(value).encode()


class FakeControlTransport:
    def __init__(self, bundle: bytes | None = None) -> None:
        self.calls: list[tuple[str, str, dict[str, str], float, bytes | None]] = []
        self.bundle = bundle

    def __call__(self, method: str, url: str, headers: dict[str, str],
                 timeout: float, body: bytes | None):
        self.calls.append((method, url, headers, timeout, body))
        if method == "GET" and url.endswith("/agent/contents") and self.bundle is not None:
            return 200, self.bundle
        if method == "POST" and url.endswith("/v1/sessions") \
                and headers.get("Content-Type", "").startswith("multipart/form-data"):
            return 201, b'{"session_id":"conv_bundle","agent_id":"ag_bundle","agent_name":"OC"}'
        if url.endswith("/events"):
            return 200, b'{"queued":true,"denied":false}'
        if method == "DELETE":
            return 200, b'{"id":"conv_created","deleted":true}'
        return 201, json.dumps({
            "id": "conv_created", "agent_id": "ag_codex", "agent_name": "Codex",
            "harness": "codex-native", "status": "idle", "archived": method == "PATCH",
            "created_at": 1,
            "updated_at": 1, "workspace": "/private/path", "items": [],
        }).encode()


def provider(transport: FakeTransport) -> OmnigentRuntimeProvider:
    return OmnigentRuntimeProvider(
        "https://runtime.example.test/", "secret-provider-token",
        transport=transport, clock=lambda: NOW,
    )


def test_inventory_is_sanitized_and_bounded() -> None:
    transport = FakeTransport({
        "/health": {"status": "ok"},
        "/v1/hosts": {"hosts": [{
            "host_id": "host_1", "name": "core", "status": "online",
            "sandbox_provider": "native", "configured_harnesses": {
                "codex": "binary-missing", "codex-native": "needs-auth",
                "claude-sdk": True, "disabled": False,
                "future-private-state": "must-not-leak",
            },
            "credential": "must-not-leak", "home": "/home/private",
        }]},
        "/v1/harnesses": {"data": [{
            "id": "codex", "label": "Codex", "secret": "must-not-leak",
            "capabilities": {"integration_mode": "cli-subprocess", "elicitation": "jsonrpc",
                             "resume": "warm-reattach", "auth": "omnigent-credential",
                             "interrupt": True, "subagents": False},
        }]},
        "/v1/sessions": {"data": [{
            "id": "conv_1", "title": "work", "status": "running", "agent_id": "ag_codex",
            "agent_name": "Codex", "host_id": "host_1", "runner_id": "runner_1",
            "runner_online": True, "host_online": True, "archived": "false",
            "pending_elicitations_count": 999_999, "created_at": 1, "updated_at": 2,
            "workspace": "/home/user/secret-project", "items": [{"content": "secret transcript"}],
            "external_session_id": "native-secret", "owner": "provider-user",
        }], "last_id": "conv_1", "has_more": True},
        "/v1/sessions/conv_1": {
            "id": "conv_1", "title": "work", "status": "idle", "agent_id": "ag_codex",
            "harness": "codex-native", "created_at": 1, "updated_at": 3,
            "total_cost_usd": 1.25,
            "usage_by_model": {
                "gpt-5.6": {"input_tokens": 100, "output_tokens": 20,
                            "total_tokens": 130, "cache_read_input_tokens": 10,
                            "total_cost_usd": 1.25},
            },
            "workspace": "/private/path", "items": [{"content": "never copy"}],
        },
    })
    adapter = provider(transport)
    capabilities = adapter.capabilities().as_dict()
    assert capabilities["upstream_version"] is None
    assert transport.calls[0][1].endswith("/health")
    host = adapter.list_hosts()[0]
    assert host.configured_harnesses == ("claude-sdk",)
    assert host.harness_readiness == {
        "claude-sdk": True, "codex": "binary-missing",
        "codex-native": "needs-auth", "disabled": False,
    }
    assert "must-not-leak" not in json.dumps(host.as_dict())
    assert adapter.list_harnesses()[0].integration_mode == "cli-subprocess"
    sessions, cursor = adapter.list_sessions(RuntimeSessionQuery(limit=20))
    shaped = sessions[0].as_dict()
    assert cursor == "conv_1"
    assert shaped["ref"] == "conv_1" and shaped["pending_elicitations"] == 10_000
    assert shaped["archived"] is False, "non-boolean upstream values must not become truthy"
    for forbidden in ("workspace", "items", "external_session_id", "owner", "credential", "home"):
        assert forbidden not in shaped
    assert "secret-provider-token" not in json.dumps(shaped)

    one = adapter.get_session("conv_1").as_dict()
    assert one["harness"] == "codex-native"
    request_url = transport.calls[-1][1]
    assert "include_items=false" in request_url
    assert "refresh_state=false" in request_url
    assert transport.calls[-1][2]["Authorization"] == "Bearer secret-provider-token"
    usage = adapter.get_session_usage("conv_1").as_dict()
    assert usage == {
        "provider": "omnigent", "session_ref": "conv_1",
        "input_tokens": 100, "output_tokens": 20, "total_tokens": 130,
        "cache_read_input_tokens": 10, "cache_creation_input_tokens": None,
        "total_cost_usd": 1.25, "reported_models": 1,
        "observed_at": NOW, "availability": "available",
    }
    assert "include_items=false" in transport.calls[-1][1]
    assert "include_liveness=false" in transport.calls[-1][1]
    assert "gpt-5.6" not in json.dumps(usage), "raw model ids stay in Provider authority"
    for invalid_ref in ("../private", "/absolute/path", "conv_1?token=secret"):
        try:
            adapter.get_session(invalid_ref)
        except ValueError:
            pass
        else:
            raise AssertionError("non-opaque Provider Session ref reached transport")


def test_usage_rejects_corrupt_or_unbounded_provider_values() -> None:
    invalid_payloads = (
        {"id": "conv_1", "total_cost_usd": float("nan")},
        {"id": "conv_1", "usage_by_model": {"model": {"input_tokens": -1}}},
        {"id": "conv_1", "usage_by_model": []},
        {"id": "another", "total_cost_usd": 1},
    )
    for payload in invalid_payloads:
        try:
            provider(FakeTransport({"/v1/sessions/conv_1": payload})).get_session_usage(
                "conv_1"
            )
        except Exception as error:
            assert type(error).__name__ == "RuntimeProviderInvalidResponse"
        else:
            raise AssertionError("invalid Omnigent usage became an OC aggregate")


def test_application_fails_closed_and_preserves_unknown() -> None:
    down = FakeTransport({"/health": URLError("down"), "/v1/hosts": URLError("down")})
    application = RuntimeApplication(
        provider(down), actor=lambda: RuntimeActor("founder", founder=True),
    )
    result = application.hosts()
    assert result["availability"] == "unavailable"
    assert result["data"] == []
    assert result["error"]["code"] == "provider_unavailable"

    denied = RuntimeApplication(
        provider(FakeTransport({"/health": {"status": "ok"}})),
        actor=lambda: RuntimeActor("member", founder=False, allowed_projects=("alpha",)),
    )
    try:
        denied.capabilities()
    except PermissionError:
        pass
    else:
        raise AssertionError("global runtime inventory must fail closed before M5 bindings")

    unhealthy = RuntimeApplication(
        provider(FakeTransport({"/health": {"status": "degraded"}})),
        actor=lambda: RuntimeActor("founder", founder=True),
    )
    result = unhealthy.capabilities()
    assert result["availability"] == "unknown"
    assert result["error"]["code"] == "provider_invalid_response"

    disabled_create = RuntimeApplication(
        provider(FakeTransport({"/health": {"status": "ok"}})),
        actor=lambda: RuntimeActor("founder", founder=True),
    ).capabilities()
    assert "create" in disabled_create["provider_control"]
    assert "create" not in disabled_create["control"]
    assert disabled_create["managed_create"] == {
        "mode": "disabled", "available": False,
        "production_ready": False, "gate": "disabled",
        "policy_binding": "atomic-session-scoped-agent",
        "delivery_guarantee": "at-most-once-reconcile",
        "unknown_resolution": "operator",
    }
    canary_create = RuntimeApplication(
        provider(FakeTransport({"/health": {"status": "ok"}})),
        actor=lambda: RuntimeActor("founder", founder=True),
        managed_create_mode="canary",
    ).capabilities()
    assert "create" in canary_create["control"]
    assert canary_create["managed_create"]["gate"] == "canary-at-most-once"
    production_create = RuntimeApplication(
        provider(FakeTransport({"/health": {"status": "ok"}})),
        actor=lambda: RuntimeActor("founder", founder=True),
        machine_platform=lambda ref: "linux",
        workitem_lookup=lambda ref: {}, agent_spec_factory=lambda *args, **kwargs: None,
        managed_create_mode="production",
    ).capabilities()
    assert production_create["managed_create"] == {
        "mode": "production", "available": True, "production_ready": True,
        "policy_binding": "atomic-session-scoped-agent",
        "delivery_guarantee": "at-most-once-reconcile",
        "unknown_resolution": "operator", "gate": "session-scoped-bundle",
    }


def test_query_validation_prevents_unbounded_reads() -> None:
    for value in (0, 201):
        try:
            RuntimeSessionQuery(limit=value)
        except ValueError:
            pass
        else:
            raise AssertionError("unbounded runtime session query was accepted")
    for routes, operation in (
        ({"/v1/sessions": {
            "data": [{"id": "x" * 257}], "last_id": None, "has_more": False,
        }}, lambda adapter: adapter.list_sessions(RuntimeSessionQuery())),
        ({"/v1/hosts": {"hosts": [{"host_id": "/private/host"}]}},
         lambda adapter: adapter.list_hosts()),
    ):
        try:
            operation(provider(FakeTransport(routes)))
        except Exception as error:
            assert type(error).__name__ == "RuntimeProviderInvalidResponse"
        else:
            raise AssertionError("invalid Provider identity was truncated or projected")


def test_control_create_stamps_recovery_label_without_copying_workspace() -> None:
    reads = FakeTransport({
        "/v1/sessions": {"data": [], "last_id": None, "has_more": False},
    })
    controls = FakeControlTransport()
    adapter = OmnigentRuntimeProvider(
        "https://runtime.example.test", "control-token", transport=reads,
        control_transport=controls, clock=lambda: NOW,
    )
    digest = "a" * 64
    assert adapter.find_session_by_intent(digest) is None
    created = adapter.create_session(RuntimeCreateIntent(
        provider_agent_ref="ag_codex", executor_kind="codex-native",
        title="managed", provider_host_ref="host_1", workspace="/private/workspace",
        initial_message="private card context",
    ), digest)
    assert created.ref == "conv_created"
    assert "workspace" not in created.as_dict()
    method, _, headers, _, raw_body = controls.calls[-1]
    body = json.loads(raw_body or b"{}")
    assert method == "POST" and headers["Authorization"] == "Bearer control-token"
    assert body["labels"] == {"oc.managed": "1", "oc.intent": digest}
    assert body["initial_items"][0]["data"]["content"][0]["text"] == "private card context"
    assert body["workspace"] == "/private/workspace", "workspace is transient Provider input"
    adapter.update_session("conv_created", RuntimeChanges(title="renamed"))
    assert controls.calls[-1][0] == "PATCH"
    assert json.loads(controls.calls[-1][4] or b"{}")["title"] == "renamed"
    adapter.interrupt_session("conv_created")
    assert controls.calls[-1][0] == "POST"
    assert json.loads(controls.calls[-1][4] or b"{}") == {"type": "interrupt", "data": {}}
    assert adapter.interrupt_session("conv_created") == {"queued": True, "denied": False}
    adapter.archive_session("conv_created")
    assert json.loads(controls.calls[-1][4] or b"{}") == {"archived": True}
    deleted = adapter.delete_session("conv_created")
    assert controls.calls[-1][0] == "DELETE" and deleted["deleted"] is True


def test_bundled_create_is_empty_atomic_and_attested_before_return() -> None:
    class Policy:
        filesystem = "workspace-write"
        shell = True
        network = False

        def model_dump(self, *, mode: str) -> dict:
            assert mode == "json"
            return {
                "version": 1, "filesystem": self.filesystem, "shell": self.shell,
                "network": self.network, "derived_from": {
                    "autonomy": "mode-a", "risk": "low",
                    "intent": "build", "kind": "engineering",
                },
            }

    compiled = compile_agent_spec(AgentSpecRequest(
        name="oc_codex", role_ref="agent://dev", harness="codex-native",
        tool_policy=Policy(), sandbox_type="linux_bwrap",
        project_ref="project://demo", workitem_ref="workitem://wi_1",
        card_ref="card://demo/unit/1",
    ))
    reads = FakeTransport({
        "/v1/sessions/conv_bundle/agent": {
            "id": "ag_bundle", "version": 1, "harness": "codex-native",
        },
        "/v1/sessions/conv_bundle": {
            "id": "conv_bundle", "agent_id": "ag_bundle", "agent_name": "OC",
            "harness": "codex-native", "status": "idle", "archived": False,
            "runner_id": None, "host_id": None, "created_at": 1, "updated_at": 1,
        },
    })
    controls = FakeControlTransport(compiled.bundle)
    adapter = OmnigentRuntimeProvider(
        "https://runtime.example.test", "control-token", transport=reads,
        control_transport=controls, clock=lambda: NOW,
    )
    created = adapter.create_session(RuntimeCreateIntent(
        provider_agent_ref=None, executor_kind="codex-native", title="managed",
        provider_host_ref="host_1", workspace="/private/workspace",
        initial_message="private context must not enter atomic create",
        agent_bundle=compiled.bundle,
        agent_bundle_sha256=hashlib.sha256(compiled.bundle).hexdigest(),
        agent_spec_revision=compiled.revision,
        agent_policy_revision=compiled.policy_revision,
    ), "c" * 64)
    assert created.session.ref == "conv_bundle"
    assert created.agent_ref == "ag_bundle" and created.agent_version == 1
    assert created.agent_bundle_sha256 == hashlib.sha256(compiled.bundle).hexdigest()
    create_call = next(call for call in controls.calls if call[0] == "POST")
    raw = create_call[4] or b""
    assert compiled.bundle in raw
    assert b'"oc.intent":"' + b"c" * 64 + b'"' in raw
    for forbidden in (b"private context", b"/private/workspace", b'"host_id"', b'"initial_items"'):
        assert forbidden not in raw
    assert any(call[0] == "GET" and call[1].endswith("/agent/contents")
               for call in controls.calls), "return requires exact raw-bundle attestation"


def test_control_receipts_and_intent_adoption_fail_closed() -> None:
    duplicate = FakeTransport({
        "/v1/sessions": {"data": [
            {"id": "conv_a", "labels": {"oc.intent": "b" * 64}},
            {"id": "conv_b", "labels": {"oc.intent": "b" * 64}},
        ], "last_id": "conv_b", "has_more": False},
    })
    try:
        provider(duplicate).find_session_by_intent("b" * 64)
    except RuntimeProviderUnavailable:
        raise AssertionError("duplicate intent must be classified as an invalid response")
    except Exception as error:
        assert type(error).__name__ == "RuntimeProviderInvalidResponse"
    else:
        raise AssertionError("duplicate intent Sessions were silently adopted")

    class BadControl(FakeControlTransport):
        def __call__(self, method, url, headers, timeout, body):
            self.calls.append((method, url, headers, timeout, body))
            if method == "DELETE":
                return 200, b'{"id":"another","deleted":true}'
            if url.endswith("/events"):
                return 200, b'{"queued":"false"}'
            return 200, b'{"id":"another","archived":true}'

    bad = OmnigentRuntimeProvider(
        "https://runtime.example.test", "control-token",
        transport=FakeTransport({}), control_transport=BadControl(), clock=lambda: NOW,
    )
    for operation in (
        lambda: bad.update_session("conv_created", RuntimeChanges(title="x")),
        lambda: bad.interrupt_session("conv_created"),
        lambda: bad.archive_session("conv_created"),
        lambda: bad.delete_session("conv_created"),
    ):
        try:
            operation()
        except Exception as error:
            assert type(error).__name__ == "RuntimeProviderInvalidResponse"
        else:
            raise AssertionError("mismatched Provider control receipt was accepted")


def test_oc_app_runtime_credential_file_is_private_and_unambiguous() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-runtime-token-") as directory:
        token_file = Path(directory) / "token"
        token_file.write_text("runtime-secret\n", encoding="utf-8")
        token_file.chmod(0o600)
        environment = {
            "OC_OMNIGENT_API_TOKEN_FILE": str(token_file),
            "OC_OMNIGENT_API_TOKEN": "",
        }
        with patch.dict(os.environ, environment, clear=False):
            assert omnigent_adapter._token_from_environment() == "runtime-secret"
        token_file.chmod(0o644)
        with patch.dict(os.environ, environment, clear=False):
            try:
                omnigent_adapter._token_from_environment()
            except RuntimeProviderUnavailable as error:
                assert "mode 600" in str(error)
            else:
                raise AssertionError("world-readable OC Runtime token was accepted")
        token_file.chmod(0o600)
        with patch.dict(os.environ, {
            **environment, "OC_OMNIGENT_API_TOKEN": "ambiguous-secret",
        }, clear=False):
            try:
                omnigent_adapter._token_from_environment()
            except RuntimeProviderUnavailable as error:
                assert "only one" in str(error)
            else:
                raise AssertionError("ambiguous OC Runtime credentials were accepted")


if __name__ == "__main__":
    test_inventory_is_sanitized_and_bounded()
    test_application_fails_closed_and_preserves_unknown()
    test_query_validation_prevents_unbounded_reads()
    test_control_create_stamps_recovery_label_without_copying_workspace()
    test_bundled_create_is_empty_atomic_and_attested_before_return()
    test_control_receipts_and_intent_adoption_fail_closed()
    test_oc_app_runtime_credential_file_is_private_and_unambiguous()
    print("runtime provider: sanitized inventory, fail-closed auth, unavailable semantics pass")
