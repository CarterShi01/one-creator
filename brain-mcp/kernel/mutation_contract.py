"""Mutation contract lookup and write wrapper backed by the Capability Catalog."""

from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from contextvars import ContextVar

import disclosure_catalog
import storage_port


class MutationContractError(RuntimeError):
    pass


APPROVAL_POLICIES = frozenset({
    "explicit-human-confirmation",
    "writer-has-workitem-scope",
    "authenticated-principal",
})

_APPROVAL = ContextVar("oc_mutation_approval", default=None)
_EXPLICIT_APPROVAL_CONSUMER = None


def bind_explicit_approval_consumer(consumer):
    """Install the Records-owned binding verifier at application assembly.

    Kernel owns the policy and fail-closed decision.  Records owns the durable
    receipt protocol.  The composition root joins them so the kernel never
    reaches back into a domain module.
    """
    global _EXPLICIT_APPROVAL_CONSUMER
    if not callable(consumer):
        raise TypeError("explicit approval consumer must be callable")
    _EXPLICIT_APPROVAL_CONSUMER = consumer


def get(name, catalog=None):
    item = disclosure_catalog.mutations(catalog).get(name)
    if not item:
        return None
    return {**item, "validate_after": list(item.get("validators") or [])}


def require(name, catalog=None):
    contract = get(name, catalog)
    if not contract:
        raise MutationContractError("mutation is not declared in capability catalog: %s" % name)
    if contract.get("status", "implemented") != "implemented":
        raise MutationContractError("mutation is not implemented: %s" % name)
    for key in ("writes", "approval", "implemented_by", "validate_after"):
        if not contract.get(key):
            raise MutationContractError("mutation %s missing %s" % (name, key))
    if contract.get("approval") not in APPROVAL_POLICIES:
        raise MutationContractError("mutation %s has unknown approval policy: %s"
                                    % (name, contract.get("approval")))
    return contract


def log_path():
    override = os.environ.get("OC_MUTATION_AUDIT_LOG")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    if storage_port.configured():
        return os.path.join(storage_port.container("ledger.audit"), "mutations.jsonl")
    raise MutationContractError(
        "Storage port is not configured; set OC_MUTATION_AUDIT_LOG only for an isolated test")


def _principal():
    try:
        import principal_ctx
        return principal_ctx.current_or(None) or "(未声明)"
    except Exception:  # noqa: BLE001
        return "(未声明)"


def _ok(result):
    return not (isinstance(result, dict) and result.get("ok") is False)


def current_approval():
    value = _APPROVAL.get()
    return dict(value) if value else {}


@contextmanager
def approval_context(approval_ref=None, approval_choice=None, approval_source=None,
                     approval_binding=None):
    value = {
        "approval_ref": str(approval_ref)[:128] if approval_ref else None,
        "approval_choice": str(approval_choice)[:32] if approval_choice else None,
        "approval_source": str(approval_source)[:64] if approval_source else None,
        "approval_binding": str(approval_binding)[:64] if approval_binding else None,
    }
    token = _APPROVAL.set({k: v for k, v in value.items() if v})
    try:
        yield
    finally:
        _APPROVAL.reset(token)


@contextmanager
def optional_approval_context(approval_ref=None, approval_choice=None, approval_source=None,
                              approval_binding=None):
    if approval_ref or approval_choice or approval_source or approval_binding:
        with approval_context(approval_ref=approval_ref, approval_choice=approval_choice,
                              approval_source=approval_source,
                              approval_binding=approval_binding):
            yield
    else:
        yield


def consume_explicit_approval(name, command, target_refs):
    """Consume the current binding before an explicit-human write.

    Callers supply their already-normalized command and target references.  The
    function is intentionally separate from ``execute`` during staged cutover:
    no legacy writer is silently granted a fabricated digest.
    """
    contract = require(name)
    if contract.get("approval") != "explicit-human-confirmation":
        return None
    binding = current_approval().get("approval_binding")
    if not binding:
        raise MutationContractError("explicit-human mutation requires approval binding")
    consumer = _EXPLICIT_APPROVAL_CONSUMER
    if consumer is None:
        raise MutationContractError("explicit approval consumer is not wired")
    try:
        return consumer(binding, name, command, target_refs)
    except ValueError as error:
        raise MutationContractError("approval binding rejected") from error


def record(contract, ok, ms, error=None):
    """Append one mutation audit row. Never records arguments and never raises."""
    try:
        row = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "mutation": str(contract.get("name"))[:80],
            "domain": str(contract.get("domain"))[:64],
            "kind": str(contract.get("kind"))[:64],
            "approval": str(contract.get("approval"))[:80],
            "principal": str(_principal())[:64],
            "hand": str(os.environ.get("OC_HAND_LABEL") or "(未声明)")[:64],
            "ok": bool(ok),
            "ms": int(ms),
        }
        if error:
            row["error"] = str(error)[:64]
        row.update(current_approval())
        path = log_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row
    except Exception:  # noqa: BLE001
        return None


def read(path=None, limit=500):
    target = path or log_path()
    if not os.path.isfile(target):
        return []
    rows = []
    with open(target, "r", encoding="utf-8") as stream:
        for line in stream:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    return rows[-limit:]


def execute(name, fn, *args, **kwargs):
    """Run a synchronous write through manifest preflight and mutation audit."""
    contract = require(name)
    start = time.time()
    try:
        result = fn(*args, **kwargs)
    except Exception as error:  # noqa: BLE001
        record(contract, False, (time.time() - start) * 1000, type(error).__name__)
        raise
    record(contract, _ok(result), (time.time() - start) * 1000)
    return result


async def execute_async(name, fn, *args, **kwargs):
    """Run an async write through manifest preflight and mutation audit."""
    contract = require(name)
    start = time.time()
    try:
        result = await fn(*args, **kwargs)
    except Exception as error:  # noqa: BLE001
        record(contract, False, (time.time() - start) * 1000, type(error).__name__)
        raise
    record(contract, _ok(result), (time.time() - start) * 1000)
    return result


__all__ = [
    "APPROVAL_POLICIES",
    "MutationContractError",
    "approval_context",
    "bind_explicit_approval_consumer",
    "consume_explicit_approval",
    "current_approval",
    "execute",
    "execute_async",
    "get",
    "log_path",
    "read",
    "record",
    "require",
    "optional_approval_context",
]
