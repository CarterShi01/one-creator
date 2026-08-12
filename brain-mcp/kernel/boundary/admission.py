#!/usr/bin/env python3
"""brain-mcp - kernel/boundary/admission: admission-key management for
the public-facing gateway.

A private network used to provide network-layer admission; once the
endpoint moved onto the public internet, being secret-free could no
longer carry that weight alone, and an application-layer equivalent
became necessary — this is the private side's own management of that
key.

The private side keeps exactly one admission ledger, storing only each
key's SHA-256 hash, never the plaintext — leaking this ledger can never
be turned back into a usable key. Plaintext appears exactly once, in
the generate call's own return value, and is never reproducible after
that; it's handed to whoever needs it through an out-of-band channel,
never committed to version control.

The ledger defaults to a machine-local state file, itself excluded from
version control.

Its path deliberately follows this module's own location. When this
module moved out of an older location into the boundary layer, that
ledger file had to move along with it — otherwise an unreadable ledger
would make the export function return an empty list, the admission
endpoint would still return success, and every hand would get an
unauthorized response. That's the worst kind of failure: nothing
errors, nobody can get in, and an unauthorized response sends a person
off double-checking their own token instead of looking in the right
direction.

Delivery chain: the public gateway asks through the tunnel directly —
a request hits an admission route, which calls this module's own export
function. An older chain pushed a bundle file up to the bus for the
gateway to fetch via git — the pre-tunnel answer to "the public side
can't reach the private side," since retired.
The one thing that actually changes for you: a revocation now takes
effect in 60 seconds at worst, limited by the gateway's own cache; the
old chain took up to 10 minutes, gated by a cron interval.

Usage:
    python3 brain-mcp/kernel/boundary/admission.py generate <label>   # prints a one-time plaintext token, visible exactly once
    python3 brain-mcp/kernel/boundary/admission.py revoke <label>
    python3 brain-mcp/kernel/boundary/admission.py list
    python3 brain-mcp/kernel/boundary/admission.py export             # the hash ledger of unrevoked keys (= what the admission endpoint returns)
    python3 brain-mcp/kernel/boundary/admission.py --selftest

"""
import argparse
import hashlib
import json
import os
import secrets
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PATH = os.path.join(_HERE, ".state", "admission_keys.json")


def _hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _load(path):
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f) or []


def _save(path, entries):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=2)
        f.write("\n")


def generate(label, path=DEFAULT_PATH, user=None, engine=None):
    """Generates a new key, returning the plaintext — visible exactly this
    once. Only its hash lands in the ledger.

    user is who this key represents. It's the entire user dimension's
    carrier on the hand side — a hand needs no login and shouldn't have
    a second account system; the token itself is the identity. label
    keeps its original meaning, a human-readable machine name; engine
    records which provider it belongs to, shown on the cockpit's own
    hands page.

    user=None is still allowed, for a legacy single-user deployment or
    bootstrapping — that key is then unattributed, and the export
    function marks it legacy, leaving the public side to decide how to
    handle it.
    """
    token = secrets.token_urlsafe(32)
    entries = _load(path)
    entry = {"label": label, "hash": _hash(token),
             "issued_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "revoked": False}
    if user:
        entry["user"] = str(user)
    if engine:
        entry["engine"] = str(engine)
    entries.append(entry)
    _save(path, entries)
    return token


def revoke(label, path=DEFAULT_PATH):
    """Revokes by label — marked revoked, never physically deleted, keeping
a trace. Returns whether an unrevoked record was actually found."""
    entries = _load(path)
    hit = False
    for e in entries:
        if e.get("label") == label and not e.get("revoked"):
            e["revoked"] = True
            hit = True
    if hit:
        _save(path, entries)
    return hit


def list_entries(path=DEFAULT_PATH):
    """The full ledger, never including plaintext — only label, hash,
issued time, and revoked status."""
    return _load(path)


def export_public(path=DEFAULT_PATH):
    """The ledger of unrevoked keys — exactly what the admission endpoint
    returns.

    ## Dual-shape delivery, to eliminate a deployment-ordering risk

    keys is the old shape, a plain array of hash strings, kept for
    compatibility. principals is the new shape, an array of objects
    each carrying a hash, user, and engine.

    Why both are sent rather than switching outright: the public
    gateway and the private brain never deploy at the same moment,
    since one lives on an exposed machine and the other on the core
    machine. Sending only the new shape would mean an old gateway
    receiving a pile of objects, comparing against a plain string set,
    and matching nothing — everyone gets an unauthorized response.
    Sending only the old shape would leave a new gateway with no user
    information. Sending both lets either version skew survive in
    either direction, at the cost of roughly one extra hash array's
    worth of bytes.

    The old keys field gets removed once both sides have upgraded — a
    separate, independently revertible narrowing step, done later.

    History: an older chain pushed a bundle file up to the bus via a
    dump script; that chain was retired once the tunnel became the
    final delivery path, and the script itself was removed.
    """
    live = [e for e in _load(path) if not e.get("revoked")]
    return {
        "keys": [e["hash"] for e in live],
        "principals": [{"h": e["hash"], "u": e.get("user") or "", "e": e.get("engine") or ""}
                       for e in live],
    }


def resolve(token, path=DEFAULT_PATH):
    """Resolves a plaintext token into its user, label, and engine. Returns
    None when not found or revoked.

    Used by the private side itself; the public side has an isomorphic
    implementation of its own in a shared frontend module.
    """
    h = _hash(token)
    for e in _load(path):
        if e.get("hash") == h and not e.get("revoked"):
            return {"user": e.get("user") or "", "label": e.get("label") or "",
                    "engine": e.get("engine") or ""}
    return None


def list_for_user(user, path=DEFAULT_PATH):
    """A given user's own hands, never including the hash — a ledger page
has no need for it, and one less field is one less leak surface."""
    return [{"label": e.get("label"), "engine": e.get("engine") or "",
             "issued_at": e.get("issued_at"), "last_seen": e.get("last_seen"),
             "revoked": bool(e.get("revoked"))}
            for e in _load(path) if (e.get("user") or "") == str(user or "")]


def revoke_for_user(label, user, path=DEFAULT_PATH):
    """Revokes by a (label, user) pair — can never revoke someone else's
    hand.

    Deliberately different from a plain label-only revoke: that's an
    operational entry point, a command line run by hand by the founder;
    this is a product entry point, the cockpit's own hands page, clicked
    by any user. A product entry point must carry an ownership check, or
    one user could revoke a different user's machine.
    """
    entries = _load(path)
    hit = False
    for e in entries:
        if e.get("label") == label and (e.get("user") or "") == str(user or "") \
                and not e.get("revoked"):
            e["revoked"] = True
            hit = True
    if hit:
        _save(path, entries)
    return hit


def touch(token_hash, path=DEFAULT_PATH):
    """Records a usage timestamp — the last-seen field on the cockpit's own
    hands page. Never raises — this is observability and must never be
    able to block a real call. A failed write is simply treated as
    unrecorded."""
    try:
        entries = _load(path)
        for e in entries:
            if e.get("hash") == token_hash and not e.get("revoked"):
                e["last_seen"] = time.strftime("%Y-%m-%dT%H:%M:%S")
                _save(path, entries)
                return True
    except Exception:  # noqa: BLE001
        pass
    return False


def verify(token, path=DEFAULT_PATH):
    """Validates whether a plaintext token is still valid, meaning
    unrevoked. The public-facing endpoint service should implement
    isomorphic logic of its own — it only ever holds the hash ledger the
    export function produces, computing a hash from the request's own
    token on the fly and comparing against that; it neither needs nor
    should ever receive the plaintext."""
    h = _hash(token)
    return any(e["hash"] == h and not e.get("revoked") for e in _load(path))


def selftest():
    ok, fail = 0, []

    def chk(name, cond):
        nonlocal ok
        if cond:
            ok += 1
        else:
            fail.append(name)

    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "keys.json")

        t1 = generate("hand-a", path=path)
        t2 = generate("hand-b", path=path)
        chk("两次生成的 token 不同", t1 != t2)

        entries = list_entries(path=path)
        blob = json.dumps(entries)
        chk("清单不含任何明文", t1 not in blob and t2 not in blob)
        chk("hash 不等于明文", entries[0]["hash"] not in (t1, t2))

        chk("生成后可校验通过", verify(t1, path=path) and verify(t2, path=path))

        pub_before = export_public(path=path)
        chk("导出清单含两把 key 的 hash", sorted(pub_before["keys"]) == sorted([_hash(t1), _hash(t2)]))

        chk("撤销命中已存在 label", revoke("hand-a", path=path))
        chk("撤销不存在 label 返回 False", not revoke("no-such-label", path=path))

        chk("撤销后校验失败", not verify(t1, path=path))
        chk("撤销不影响另一把", verify(t2, path=path))

        pub_after = export_public(path=path)
        chk("撤销后导出清单只剩未撤销的那把", pub_after["keys"] == [_hash(t2)])

    # tokens carrying a user, in their own isolated ledger, without
    # disturbing the preconditions of the group above
    with tempfile.TemporaryDirectory() as tmp2:
        path = os.path.join(tmp2, "keys.json")
        legacy = generate("legacy-hand", path=path)                       # no user attached
        t3 = generate("mac-air", path=path, user="carter", engine="cc")

        chk("resolve 回出 user/engine",
            resolve(t3, path=path) == {"user": "carter", "label": "mac-air", "engine": "cc"})
        chk("resolve 未知 token → None", resolve("no-such-token", path=path) is None)
        chk("legacy 条目(无 user)resolve 出空 user —— 不假装它属于谁",
            resolve(legacy, path=path)["user"] == "")

        pub = export_public(path=path)
        chk("★双形状:旧 keys 仍是纯字符串数组(老网关拿到它不炸)",
            all(isinstance(k, str) for k in pub["keys"]))
        chk("★双形状:新 principals 带 user",
            {"h": _hash(t3), "u": "carter", "e": "cc"} in pub["principals"])
        chk("★双形状:两边条目数一致(不会有一边多一把)",
            len(pub["keys"]) == len(pub["principals"]))

        chk("按用户列手:只列自己的",
            [h["label"] for h in list_for_user("carter", path=path)] == ["mac-air"])
        chk("按用户列手:不含 hash(台账页不需要,少一处泄漏面)",
            all("hash" not in h for h in list_for_user("carter", path=path)))
        chk("legacy 手不归任何用户", list_for_user("carter", path=path) != []
            and all(h["label"] != "legacy-hand" for h in list_for_user("carter", path=path)))

        t4 = generate("win-box", path=path, user="carter", engine="codex")
        chk("touch 记 last_seen", touch(_hash(t4), path=path))
        chk("last_seen 出现在台账里",
            any(h["last_seen"] for h in list_for_user("carter", path=path)
                if h["label"] == "win-box"))
        chk("touch 未知 hash 不抛、返回 False", touch("deadbeef", path=path) is False)

        chk("★撤销别人的手 → 不命中(产品入口必须带归属校验)",
            not revoke_for_user("mac-air", "tseme", path=path))
        chk("撤销自己的手 → 命中(上一步没误伤)",
            revoke_for_user("mac-air", "carter", path=path))
        chk("撤销后 resolve 为 None", resolve(t3, path=path) is None)
        chk("撤销后不再出现在导出清单",
            _hash(t3) not in export_public(path=path)["keys"])

    print(f"admission selftest: {ok} 过 · {len(fail)} 败")
    for f in fail:
        print(f"  ✗ {f}")
    return not fail


def main(argv=None):
    ap = argparse.ArgumentParser(description="公网 bundle 端点准入 key 管理")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--path", default=DEFAULT_PATH)
    sub = ap.add_subparsers(dest="cmd")
    g = sub.add_parser("generate")
    g.add_argument("label")
    g.add_argument("--user", default=None, help="这把 key 代表谁(实施计划 W1;留空 = 未归属)")
    g.add_argument("--engine", default=None, help="引擎简名,如 cc / codex")
    r = sub.add_parser("revoke")
    r.add_argument("label")
    sub.add_parser("list")
    sub.add_parser("export")
    a = ap.parse_args(argv)

    if a.selftest:
        return 0 if selftest() else 1

    if a.cmd == "generate":
        token = generate(a.label, path=a.path, user=a.user, engine=a.engine)
        print(token)
    elif a.cmd == "revoke":
        print("撤销成功" if revoke(a.label, path=a.path) else "未找到未撤销的该 label")
    elif a.cmd == "list":
        print(json.dumps(list_entries(path=a.path), ensure_ascii=False, indent=2))
    elif a.cmd == "export":
        print(json.dumps(export_public(path=a.path), ensure_ascii=False, indent=2))
    else:
        ap.print_help()
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
