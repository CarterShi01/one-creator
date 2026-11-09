"""Signed Plan cache, offline grace, Free fallback, and real Schedule gate."""

from __future__ import annotations

import asyncio
import base64
import datetime
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from oc_app.modules.plan import PlanAccess, PlanLeaseRefresher
from oc_app.modules.schedule.application import ScheduleActor, ScheduleApplication


NOW = datetime.datetime(2026, 10, 31, 8, 0, tzinfo=datetime.UTC)
INSTANCE_ID = "a" * 32
THUMBPRINT = "b" * 64
OFFICIAL_HOME = "https://oc.example.test"


def b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def write_cache(path: Path, *, private_key: Ed25519PrivateKey,
                expires: datetime.datetime, grace: datetime.datetime) -> None:
    public = private_key.public_key()
    der = public.public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    key_id = hashlib.sha256(der).hexdigest()[:24]
    payload = {
        "schema": "contextoctopus.activation/1",
        "audience": "contextoctopus.instance.activation",
        "issuer": OFFICIAL_HOME,
        "lease_id": "lease_test_01",
        "key_id": key_id,
        "account_id": "acct_test_01",
        "instance_id": INSTANCE_ID,
        "public_key_thumbprint": THUMBPRINT,
        "plan_id": "personal_pro",
        "catalog_version": 1,
        "capabilities": ["projects.core", "work.scheduling"],
        "issued_at": NOW.isoformat().replace("+00:00", "Z"),
        "not_before": (NOW - datetime.timedelta(seconds=30)).isoformat().replace("+00:00", "Z"),
        "expires_at": expires.isoformat().replace("+00:00", "Z"),
        "offline_grace_until": grace.isoformat().replace("+00:00", "Z"),
    }
    encoded = b64url(json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    ).encode())
    token = f"act1.{encoded}.{b64url(private_key.sign(encoded.encode()))}"
    document = {
        "schema": "contextoctopus.activation-cache/1",
        "official_home": OFFICIAL_HOME,
        "instance_id": INSTANCE_ID,
        "public_key_thumbprint": THUMBPRINT,
        "plan_id": "personal_pro",
        "catalog_version": 1,
        "activation_token": token,
        "verification_keys": [{
            "key_id": key_id,
            "public_key_pem": public.public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
            ).decode(),
        }],
        "refreshed_at": NOW.isoformat().replace("+00:00", "Z"),
    }
    path.write_text(json.dumps(document, sort_keys=True), encoding="utf-8")
    path.chmod(0o600)


class Provider:
    def __init__(self) -> None:
        self.creates = 0

    def create(self, prompt, schedule, name, deliver, skills, model, provider):
        self.creates += 1
        return {"id": "schedule-01", "prompt": prompt, "schedule": schedule}


class Ownership:
    def claim(self, job_id, principal_id):
        assert (job_id, principal_id) == ("schedule-01", "owner")

    def owner_of(self, job_id):
        return "owner"


def application(access: PlanAccess, provider: Provider) -> ScheduleApplication:
    return ScheduleApplication(
        provider, Ownership(),
        actor=lambda: ScheduleActor(
            principal_id="owner", permissions=frozenset({"schedule.manage"}),
        ),
        capability=access.decision,
    )


async def check_background_refresh(instance_root: Path) -> None:
    calls: list[Path] = []

    def refresh(root: Path) -> dict[str, object]:
        calls.append(root)
        return {"plan_id": "free" if len(calls) == 1 else "personal_pro"}

    refresher = PlanLeaseRefresher(
        instance_root,
        refresh=refresh,
        free_interval_seconds=0.01,
        paid_interval_seconds=60,
        retry_interval_seconds=0.01,
    )
    async with refresher.lifespan():
        for _ in range(100):
            if len(calls) >= 2:
                break
            await asyncio.sleep(0.005)
    assert calls[:2] == [instance_root, instance_root]
    assert refresher.last_result == {"plan_id": "personal_pro"}
    assert refresher.last_error is None


def check_pinned_trust(path: Path, official_key: Ed25519PrivateKey) -> None:
    """Only pinned keys verify a lease; a protected build cannot be switched off."""
    from oc_app.modules.plan.application import access

    def instance(**options) -> PlanAccess:
        return PlanAccess(path, official_home=OFFICIAL_HOME, instance_id=INSTANCE_ID,
                          public_key_thumbprint=THUMBPRINT, clock=lambda: NOW, **options)

    def lease(key: Ed25519PrivateKey) -> None:
        write_cache(path, private_key=key, expires=NOW + datetime.timedelta(days=7),
                    grace=NOW + datetime.timedelta(days=21))

    # Every key pinned in the repository must be well formed: a malformed
    # entry would silently leave paying customers on Free.
    assert len(access._pinned_keys()) == len(access._PINNED_ACTIVATION_KEYS)

    public = official_key.public_key()
    der = public.public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    key_id = hashlib.sha256(der).hexdigest()[:24]
    forger = Ed25519PrivateKey.generate()

    # A lease whose cache carries its own, self-consistent signing key is the
    # forgery a private-Instance operator can produce.  It verifies only when
    # the keys delivered with the lease are trusted (a development checkout).
    lease(forger)
    assert instance(enforced=True).decision("work.scheduling")["allowed"] is True
    pinned = instance(enforced=True, trusted_keys={key_id: public})
    assert pinned.decision("work.scheduling") == {
        "allowed": False, "capability": "work.scheduling", "plan_id": "free",
        "state": "needs_attention", "reason": "activation-evidence-invalid",
        "expires_at": None, "offline_grace_until": None,
    }
    lease(official_key)
    assert pinned.decision("work.scheduling")["allowed"] is True

    # The protected product: enforcement and trust come from the build, not
    # from the caller, the environment, or the cache.
    raw = base64.b64encode(public.public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    saved = (access._PROTECTED_BUILD, dict(access._PINNED_ACTIVATION_KEYS),
             os.environ.pop("OC_PLAN_ENFORCED", None))
    try:
        access._PROTECTED_BUILD = True
        access._PINNED_ACTIVATION_KEYS.clear()
        assert PlanAccess(None, enforced=False).decision("work.scheduling")["allowed"] is False
        assert PlanAccess.from_environment().status()["state"] == "needs_attention"
        assert instance(enforced=False).decision("work.scheduling")["allowed"] is False
        lease(forger)
        assert instance(enforced=True, trusted_keys={
            hashlib.sha256(forger.public_key().public_bytes(
                serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo,
            )).hexdigest()[:24]: forger.public_key(),
        }).decision("work.scheduling")["allowed"] is False
        access._PINNED_ACTIVATION_KEYS[key_id] = raw
        assert instance(enforced=False).decision("work.scheduling")["allowed"] is False
        lease(official_key)
        assert instance(enforced=False).decision("work.scheduling")["allowed"] is True
        access._PINNED_ACTIVATION_KEYS.clear()
        access._PINNED_ACTIVATION_KEYS["0" * 24] = raw  # an ID that is not the key's
        assert instance(enforced=False).decision("work.scheduling")["allowed"] is False
    finally:
        access._PROTECTED_BUILD = saved[0]
        access._PINNED_ACTIVATION_KEYS.clear()
        access._PINNED_ACTIVATION_KEYS.update(saved[1])
        if saved[2] is not None:
            os.environ["OC_PLAN_ENFORCED"] = saved[2]


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-plan-access-") as directory:
        path = Path(directory) / "activation-cache.json"
        signing_key = Ed25519PrivateKey.generate()
        write_cache(
            path, private_key=signing_key,
            expires=NOW + datetime.timedelta(days=7),
            grace=NOW + datetime.timedelta(days=21),
        )
        active = PlanAccess(
            path, enforced=True, official_home=OFFICIAL_HOME,
            instance_id=INSTANCE_ID, public_key_thumbprint=THUMBPRINT,
            clock=lambda: NOW,
        )
        assert active.decision("work.scheduling") == {
            "allowed": True, "capability": "work.scheduling", "plan_id": "personal_pro",
            "state": "active", "reason": "capability-granted",
            "expires_at": "2026-11-07T08:00:00Z",
            "offline_grace_until": "2026-11-21T08:00:00Z",
        }
        binding_path = Path(directory) / "official-binding.json"
        binding_path.write_text(json.dumps({
            "schema": "contextoctopus.official-binding/1",
            "official_home": OFFICIAL_HOME,
            "instance_id": INSTANCE_ID,
            "public_key_thumbprint": THUMBPRINT,
            "plan_id": "free",
            "account": {
                "owner_id": "acct_test_01", "email": "owner@example.test",
                "display_name": "Owner", "issuer": OFFICIAL_HOME,
                "subject": "owner-01",
            },
            "claimed_at": NOW.isoformat().replace("+00:00", "Z"),
        }, sort_keys=True), encoding="utf-8")
        binding_path.chmod(0o600)
        discovered = PlanAccess(
            path, enforced=True, binding_path=binding_path, clock=lambda: NOW,
        )
        assert discovered.decision("work.scheduling")["allowed"] is True
        provider = Provider()
        created = asyncio.run(application(active, provider).create_schedule(
            prompt="Daily review", schedule="0 9 * * *",
        ))
        assert created["ok"] is True and provider.creates == 1

        offline = PlanAccess(
            path, enforced=True, official_home=OFFICIAL_HOME,
            instance_id=INSTANCE_ID, public_key_thumbprint=THUMBPRINT,
            clock=lambda: NOW + datetime.timedelta(days=8),
        )
        assert offline.decision("work.scheduling")["state"] == "offline_grace"

        expired = PlanAccess(
            path, enforced=True, official_home=OFFICIAL_HOME,
            instance_id=INSTANCE_ID, public_key_thumbprint=THUMBPRINT,
            clock=lambda: NOW + datetime.timedelta(days=22),
        )
        blocked_provider = Provider()
        blocked = asyncio.run(application(expired, blocked_provider).create_schedule(
            prompt="Must not reach provider", schedule="0 9 * * *",
        ))
        assert blocked == {"ok": False, "error": {
            "code": "plan-capability-required",
            "message": "Personal Pro is required to create a schedule.",
            "capability": "work.scheduling", "plan_id": "free",
            "state": "needs_attention",
        }}
        assert blocked_provider.creates == 0

        tampered = json.loads(path.read_text(encoding="utf-8"))
        tampered["activation_token"] += "!"
        path.write_text(json.dumps(tampered), encoding="utf-8")
        path.chmod(0o600)
        assert active.decision("work.scheduling")["allowed"] is False

        write_cache(
            path, private_key=signing_key,
            expires=NOW + datetime.timedelta(days=7),
            grace=NOW + datetime.timedelta(days=21),
        )
        tampered = json.loads(path.read_text(encoding="utf-8"))
        tampered["plan_id"] = "enterprise"
        path.write_text(json.dumps(tampered), encoding="utf-8")
        path.chmod(0o600)
        assert active.decision("work.scheduling")["allowed"] is False

        unmanaged = PlanAccess(None, enforced=False)
        assert unmanaged.decision("work.scheduling")["allowed"] is True
        check_pinned_trust(path, signing_key)
        asyncio.run(check_background_refresh(Path(directory)))


if __name__ == "__main__":
    check()
    print("OC Plan access: signed lease, offline grace, Free fallback and Schedule gate pass")
