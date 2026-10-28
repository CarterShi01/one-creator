"""Generic Host-owned sessions using only the pinned Provider's public v1 API.

Executed by the Provider's Python, not OC's shared environment. No IDE session
or credential is copied; the official Provider login supplies authentication.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import importlib.metadata
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import uuid

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from hands.adapters import adapter
from distribution.client.omnigent_host import (
    UPSTREAM_COMMIT, UPSTREAM_REQUIREMENT, host_ref_from_status, load_server,
    read_agent_extras,
)
from distribution.client.state.layout import atomic_private_write

_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._~-]{0,255}$")


@contextmanager
def request_lock(path: Path):
    """Serialize one local create transaction; do not hold the credential lock."""
    import fcntl
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "rb") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def runtime_facts(name: str) -> dict:
    selected = adapter(name)
    missing = [module for module in selected.modules if importlib.util.find_spec(module) is None]
    binary = not selected.binary or shutil.which(selected.binary) is not None
    return {"agent": selected.name, "harness": selected.harness,
            "dependencies_available": not missing and binary,
            "missing_modules": missing, "binary_available": binary,
            "authorization": "not-verified", "execution": "not-verified"}


def sandbox_facts() -> dict:
    """Prerequisites of the unchanged caller_process bundle, for every Agent.

    This mirrors the pinned Provider's platform default. Presence is not proof
    that namespaces/security policy permit activation; a real turn still is.
    """
    if sys.platform.startswith("linux"):
        kind, binary = "linux_bwrap", "bwrap"
    elif sys.platform == "darwin":
        kind, binary = "darwin_seatbelt", "sandbox-exec"
    else:
        kind, binary = "unsupported-host-platform", None
    return {"sandbox": kind, "sandbox_binary": binary,
            "sandbox_dependencies_available": binary is not None and shutil.which(binary) is not None,
            "sandbox_execution": "not-verified"}


def _provider_terminal_contract(harness: str):
    """Use the installed Provider's capability and version contract, not an Agent list."""
    from omnigent.harness_plugins import harness_capabilities
    from omnigent.util.tmux_compat import MIN_TMUX_VERSION, tmux_version
    capability = harness_capabilities().get(harness)
    if capability is None:
        raise ValueError("Provider has no declared capability for this harness")
    return capability.integration_mode.value, MIN_TMUX_VERSION, tmux_version


def managed_terminal_facts(harness: str) -> dict:
    """Probe tmux only for Provider-declared native TUI execution.

    Adapter strategy describes CLI delegation, not terminal requirements: Pi
    delegates a native command but is a cli-subprocess harness. Unknown Provider
    metadata remains unknown; neither SDK nor unknown is inferred from a name.
    """
    terminal = {"required": None, "integration_mode": None, "binary": None,
                "version": None, "minimum_version": None, "state": "unknown",
                "reason": "provider-terminal-contract-unavailable"}
    available = None
    try:
        mode, minimum, probe = _provider_terminal_contract(harness)
        terminal["integration_mode"] = mode
        if mode in {"sdk-in-process", "cli-subprocess", "acp-subprocess", "native-server"}:
            terminal.update(required=False, state="not-required", reason=None)
            available = True
        elif mode == "native-tui" and sys.platform != "win32":
            terminal.update(required=True, binary="tmux", minimum_version=".".join(map(str, minimum)))
            binary = shutil.which("tmux")
            version = probe(binary) if binary else None
            terminal["version"] = ".".join(map(str, version)) if version is not None else None
            if binary is None:
                terminal.update(state="binary-missing", reason="tmux-not-on-path")
                available = False
            elif version is None:
                terminal.update(state="unknown", reason="tmux-version-unreadable")
            elif version < minimum:
                terminal.update(state="version-too-low", reason="tmux-below-provider-minimum")
                available = False
            else:
                terminal.update(state="available", reason=None)
                available = True
        else:
            terminal["reason"] = "unsupported-terminal-contract"
    except Exception:
        # Provider metadata/probes may fail or change across versions. Preserve
        # unknown, without leaking external exception text or assuming ready.
        terminal.update(state="unknown", reason="provider-terminal-probe-failed")
    return {"managed_terminal": terminal,
            "managed_terminal_dependencies_available": available}


def prepare(name: str, state: Path) -> dict:
    """Add declared optional extras, without changing the pinned source or service."""
    with request_lock(state.parent / "agent-extras.lock"):
        return _prepare(name, state)


def _prepare(name: str, state: Path) -> dict:
    selected = adapter(name)
    if not selected.extras:
        return {**runtime_facts(name), "changed": False}
    receipt = state.parent / "agent-extras.json"
    extras = sorted(set(read_agent_extras(receipt)) | set(selected.extras))
    distribution = importlib.metadata.distribution("omnigent")
    source = json.loads(distribution.read_text("direct_url.json") or "{}")
    requirement_base = UPSTREAM_REQUIREMENT
    if source.get("vcs_info", {}).get("commit_id") != UPSTREAM_COMMIT:
        try:
            install = json.loads(state.read_text(encoding="utf-8"))
            artifact = Path(str(install["artifact_path"])).resolve(strict=True)
            expected = str(install["artifact_sha256"])
            archive_hashes = source.get("archive_info", {}).get("hashes", {})
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
            raise RuntimeError(
                "Provider source does not match the OC lock; refusing dependency changes"
            ) from error
        if (
            install.get("schema") != "oc.omnigent-host-install/1"
            or install.get("source_kind") != "oc-runtime-wheel"
            or archive_hashes.get("sha256") != expected
            or hashlib.sha256(artifact.read_bytes()).hexdigest() != expected
        ):
            raise RuntimeError(
                "Provider runtime wheel does not match the OC receipt; refusing dependency changes"
            )
        requirement_base = artifact.as_uri()
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("uv is required to prepare optional Agent dependencies")
    facts = runtime_facts(name)
    if not facts["dependencies_available"]:
        requirement = f"omnigent[{','.join(extras)}] @ {requirement_base}"
        subprocess.run([uv, "pip", "install", "--python", sys.executable, requirement], check=True)
        importlib.invalidate_caches()
    facts = runtime_facts(name)
    if not facts["dependencies_available"]:
        raise RuntimeError("Agent dependencies remain unavailable after installation")
    # The package installer owns package state; this bounded receipt only records
    # the explicitly requested extras. No Provider credential or Session is stored.
    atomic_private_write(receipt, (json.dumps({"schema": "oc.agent-extras/1",
        "upstream_commit": UPSTREAM_COMMIT, "extras": extras}) + "\n").encode())
    return {**facts, "prepared_extras": extras}


def agent_bundle(name: str) -> bytes:
    """The same standard Agent spec works for native and SDK adapters."""
    selected = adapter(name)
    spec = {"spec_version": 1, "name": "oc-" + selected.id,
            "executor": {"type": "omnigent", "config": {"harness": selected.harness}},
            "os_env": {"type": "caller_process", "cwd": "."}}
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w:gz") as archive:
        body = json.dumps(spec).encode()
        entry = tarfile.TarInfo("config.yaml")
        entry.size = len(body)
        entry.mode = 0o600
        archive.addfile(entry, io.BytesIO(body))
    return output.getvalue()


class ProviderSessions:
    """One protocol adapter for every engine; exact refs, bounded replies, no redirects."""

    def __init__(self, server: str):
        import httpx
        from omnigent.cli_auth import load_token, refresh_stored_token
        self.server = server
        token = load_token(server, min_remaining_seconds=60) or refresh_stored_token(server)
        if not token:
            raise RuntimeError("Provider login required; use oc connect with the same OC account")
        self.http = httpx.Client(base_url=server, timeout=30, follow_redirects=False,
            headers={"Authorization": "Bearer " + token, "X-Omnigent-Client": "oc-client"})

    def close(self):
        self.http.close()

    def request(self, method: str, path: str, **kwargs) -> dict:
        with self.http.stream(method, path, **kwargs) as response:
            if not 200 <= response.status_code < 300:
                raise RuntimeError(f"Provider {method} {path} rejected (HTTP {response.status_code})")
            chunks, size = [], 0
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > 2 * 1024 * 1024:
                    raise RuntimeError("Provider response exceeded the bound")
                chunks.append(chunk)
        result = json.loads(b"".join(chunks))
        if not isinstance(result, dict):
            raise RuntimeError("Provider response is not an object")
        return result

    def host_ref(self) -> str:
        binary = Path(sys.executable).parent / "omnigent"
        result = subprocess.run([str(binary), "host", "status", "--server", self.server,
                                 "--json"], capture_output=True, text=True, check=True)
        return host_ref_from_status(result.stdout, server=self.server)

    def check(self, name: str) -> dict:
        facts = {**runtime_facts(name), **sandbox_facts()}
        facts.update(managed_terminal_facts(facts["harness"]))
        host = self.request("GET", "/v1/hosts/" + self.host_ref())
        readiness = host.get("configured_harnesses") or host.get("harness_readiness") or {}
        value = readiness.get(facts["harness"]) if isinstance(readiness, dict) else None
        online = host.get("status") == "online" or host.get("online") is True
        unverified = ["model-turn-and-entitlement", "sandbox-activation",
                      "tool-permissions-and-human-approvals", "session-recovery"]
        if facts["managed_terminal"]["required"] is not False:
            unverified.append("managed-terminal-activation")
        return {**facts, "provider_reported_readiness": value,
                "host_online": online,
                "preflight_available": all(item is True for item in (
                    facts["dependencies_available"], facts["sandbox_dependencies_available"],
                    facts["managed_terminal_dependencies_available"], online, value)),
                "execution_unverified": unverified,
                "authorization": "provider-reported" if value is True else "not-verified"}

    @staticmethod
    def _ref(value: str) -> str:
        if not _REF.fullmatch(value):
            raise ValueError("invalid Provider Session ref")
        return value

    def inspect(self, ref: str) -> dict:
        return self.request("GET", "/v1/sessions/" + self._ref(ref))

    def require_local(self, ref: str) -> dict:
        result = self.inspect(ref)
        labels = result.get("labels") or {}
        host = self.host_ref()
        if (not isinstance(labels, dict) or result.get("host_id") != host
                or labels.get("oc.client.host") != host or labels.get("oc.client.session") != "1"):
            raise RuntimeError("Session is not an OC Client resident session on this Host")
        return result

    def send(self, ref: str, prompt: str, delivery: str) -> dict:
        self.require_local(ref)
        if not prompt or len(prompt) > 131072 or not 1 <= len(delivery) <= 128:
            raise ValueError("message or delivery key exceeds its bound")
        stable = hashlib.sha256((ref + ":" + delivery).encode()).hexdigest()[:32]
        return self.request("POST", f"/v1/sessions/{self._ref(ref)}/events", json={
            "type": "message", "data": {"role": "user", "stable_id": stable,
                "content": [{"type": "input_text", "text": prompt}]}})

    def send_once(self, ref: str, prompt: str, delivery: str, state: Path) -> dict:
        """Do not assume SDK event ingestion honors native stable_id dedupe."""
        self._ref(ref)
        if not prompt or len(prompt) > 131072 or not 1 <= len(delivery) <= 128:
            raise ValueError("message or delivery key exceeds its bound")
        key = hashlib.sha256(json.dumps([self.server, ref, delivery]).encode()).hexdigest()
        journal = state.parent / "resident-deliveries" / (key + ".json")
        fingerprint = hashlib.sha256(prompt.encode()).hexdigest()
        with request_lock(journal.with_suffix(".lock")):
            self.require_local(ref)
            if journal.is_symlink():
                raise RuntimeError("Message journal must not be a symlink")
            if journal.exists():
                if not journal.is_file() or journal.stat().st_size > 16384:
                    raise RuntimeError("Message journal exceeds its bound")
                saved = json.loads(journal.read_text())
                if not isinstance(saved, dict) or saved.get("schema") != "oc.resident-delivery/1":
                    raise RuntimeError("Message journal has an unsupported schema")
                if saved.get("fingerprint") != fingerprint:
                    raise RuntimeError("Delivery key belongs to a different message")
                if saved.get("submitted") is not True:
                    raise RuntimeError("Message outcome is uncertain; inspect Provider items before any new delivery")
                return {"submitted": True, "reused": True, "item_id": saved.get("item_id")}
            saved = {"schema": "oc.resident-delivery/1", "fingerprint": fingerprint}
            atomic_private_write(journal, json.dumps(saved).encode())
            result = self.send(ref, prompt, delivery)
            if result.get("denied") is True or result.get("queued") is not True:
                raise RuntimeError("Provider did not accept the message for execution")
            item = result.get("item_id")
            if item is not None:
                self._ref(item)
            atomic_private_write(journal, json.dumps({**saved, "submitted": True, "item_id": item}).encode())
            return {"submitted": True, "reused": False, "item_id": item}

    def create(self, name: str, workspace: str, *, request_id: str, title: str | None = None,
               journal: Path | None = None) -> dict:
        selected = adapter(name)
        if not _REF.fullmatch(request_id):
            raise ValueError("invalid request id")
        if title is not None and (not title.strip() or len(title) > 200):
            raise ValueError("title must contain 1 to 200 characters")
        facts = self.check(name)
        if not facts["dependencies_available"]:
            raise RuntimeError(f"Agent dependencies missing; run oc agent prepare {selected.name}")
        if facts.get("sandbox_dependencies_available") is not True:
            raise RuntimeError("Default Provider sandbox dependencies missing; install the platform sandbox (Linux: bubblewrap). Sandboxing is not disabled automatically")
        if facts.get("managed_terminal_dependencies_available") is not True:
            raise RuntimeError("Managed terminal prerequisites unavailable or unknown; run oc agent check to inspect the Provider-required tmux version")
        if not facts["host_online"] or facts["provider_reported_readiness"] is not True:
            raise RuntimeError("Host or Agent is not reported ready; check Provider setup and authorization")
        root = Path(workspace).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("workspace must be a directory")
        host = self.host_ref()
        labels = {"oc.client.session": "1", "oc.client.host": host,
                  "oc.client.request": request_id, "oc.client.agent": selected.id}
        fingerprint = hashlib.sha256(json.dumps([self.server, host, selected.id, str(root), title]).encode()).hexdigest()
        if journal is not None and journal.is_symlink():
            raise RuntimeError("Resident journal must not be a symlink")
        if journal is not None and journal.exists():
            if not journal.is_file() or journal.stat().st_size > 16384:
                raise RuntimeError("Resident journal exceeds its bound")
            saved = json.loads(journal.read_text())
            if not isinstance(saved, dict) or saved.get("schema") != "oc.resident-request/1":
                raise RuntimeError("Resident journal has an unsupported schema")
            if saved.get("fingerprint") != fingerprint:
                raise RuntimeError("Resident request id belongs to a different launch")
            if not saved.get("session_ref"):
                raise RuntimeError("Resident create outcome is uncertain; reconcile the Provider request label before retrying")
            snapshot = self.require_local(saved["session_ref"])
            if snapshot.get("harness") not in selected.harnesses:
                raise RuntimeError("Saved Session Agent does not match the requested launch")
            return {"session_ref": saved["session_ref"], "host_ref": host,
                    "agent": selected.name, "status": snapshot.get("status"),
                    "request_id": request_id, "resident": True, "reused": True}
        if journal is not None:
            atomic_private_write(journal, json.dumps({"schema": "oc.resident-request/1",
                "fingerprint": fingerprint, "request_id": request_id}).encode())
        metadata = {"host_id": host, "host_type": "external", "workspace": str(root),
                    "labels": labels, "title": title or f"OC {selected.label}"}
        response = self.request("POST", "/v1/sessions", data={"metadata": json.dumps(metadata)},
            files={"bundle": ("agent.tar.gz", agent_bundle(name), "application/gzip")})
        ref = self._ref(str(response.get("session_id") or ""))
        if journal is not None:
            atomic_private_write(journal, json.dumps({"schema": "oc.resident-request/1",
                "fingerprint": fingerprint, "request_id": request_id, "session_ref": ref}).encode())
        snapshot = self.inspect(ref)
        if snapshot.get("host_id") != host or snapshot.get("harness") not in selected.harnesses:
            raise RuntimeError("Created Session placement does not match the requested Host/Agent")
        return {"session_ref": ref, "host_ref": host, "agent": selected.name,
                "status": snapshot.get("status"), "request_id": request_id,
                "resident": True, "execution": "not-verified"}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="oc agent")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    sub = parser.add_subparsers(dest="action", required=True)
    for command in ("check", "prepare", "require"):
        sub.add_parser(command).add_argument("agent")
    background = sub.add_parser("background")
    background.add_argument("agent")
    background.add_argument("--workspace", required=True)
    background.add_argument("--request-id", default=None)
    background.add_argument("--title")
    background.add_argument("--prompt", "-p")
    session = sub.add_parser("session")
    session.add_argument("operation", choices=("status", "send", "stop"))
    session.add_argument("ref")
    session.add_argument("--prompt", "-p")
    session.add_argument("--delivery-key", default=None)
    args = parser.parse_args(argv)
    client = None
    try:
        if args.action == "require":
            result = runtime_facts(args.agent)
            if not result["dependencies_available"]:
                raise RuntimeError(f"Agent dependencies missing; run oc agent prepare {adapter(args.agent).name}")
        elif args.action == "prepare":
            result = prepare(args.agent, args.state)
        else:
            client = ProviderSessions(load_server(args.config))
            if args.action == "check":
                result = client.check(args.agent)
            elif args.action == "background":
                request_id = args.request_id or uuid.uuid4().hex
                print(f"Resident request: {request_id}; do not blindly retry an uncertain create.", file=sys.stderr)
                if not _REF.fullmatch(request_id):
                    raise ValueError("invalid request id")
                journal = args.state.parent / "resident-requests" / (request_id + ".json")
                with request_lock(journal.with_suffix(".lock")):
                    result = client.create(args.agent, args.workspace, request_id=request_id, title=args.title, journal=journal)
                if args.prompt:
                    client.send_once(result["session_ref"], args.prompt, request_id, args.state)
                    result["message_submitted"] = True
            else:
                snapshot = client.require_local(args.ref)
                if args.operation == "send":
                    delivery = args.delivery_key or uuid.uuid4().hex
                    print(f"Resident delivery: {delivery}; reuse this key when retrying.", file=sys.stderr)
                    client.send_once(args.ref, args.prompt or "", delivery, args.state)
                elif args.operation == "stop":
                    client.request("POST", f"/v1/sessions/{args.ref}/events", json={"type": "stop_session", "data": {}})
                snapshot = client.require_local(args.ref)
                result = {"session_ref": args.ref, "status": snapshot.get("status"),
                          "harness": snapshot.get("harness"), "operation": args.operation,
                          "runner_online": snapshot.get("runner_online"),
                          "execution_error": (snapshot.get("last_task_error") or {}).get("code")}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as error:
        # Upstream exceptions can contain headers, environment or response
        # bodies. Only our controlled diagnostic text crosses this boundary.
        detail = str(error) if type(error) in {ValueError, RuntimeError} else type(error).__name__
        print("OC Agent runtime: " + detail, file=sys.stderr)
        return 1
    finally:
        if client:
            client.close()


if __name__ == "__main__":
    raise SystemExit(main())
