"""brain-mcp - tenancy/password: password derivation and verification
(scrypt, pure stdlib).

## Why we can't reuse the one in `cockpit/panel/src/session.ts`

That module's `sameSecret()` is a **fixed-length sha256 comparison**,
meant for "verify a plaintext already sitting in env" -- in the
single-user case there's no stored password at all, so storage strength
was never a concern.

Once there's a user table, it is one: anything written to disk must be
assumed to leak eventually. sha256 is **designed for speed**, and
brute-forcing a password against a leaked hash is routine work on a
GPU; scrypt has **memory hardness**, so the same hardware is orders of
magnitude slower against it.

## Parameters

`n=16384, r=8, p=1, dklen=32` -- the interactive-login tier from RFC
7914. The parameters are **stored with each record**, not hardcoded:
when the cost is raised later, old records can still verify against
their own parameters, without forcing everyone to reset their password
at once (exactly the kind of migration most likely to lock people out).

Warning: CPython's `hashlib.scrypt` requires OpenSSL 1.1+; when it's
missing, `hashlib` doesn't export that symbol. This module **does not
silently fall back to sha256** -- that would quietly weaken the
strength without anyone knowing. It raises instead, and it's on the
deployer to provide OpenSSL.
"""
import hashlib
import hmac
import os

ALGO = "scrypt"
N = 16384
R = 8
P = 1
DKLEN = 32
SALT_BYTES = 16


class ScryptUnavailable(RuntimeError):
    """The runtime's hashlib has no scrypt. **No fallback** -- see the module docstring."""


def _derive(plain, salt, n, r, p, dklen):
    if not hasattr(hashlib, "scrypt"):
        raise ScryptUnavailable("hashlib.scrypt 不可用(需 OpenSSL 1.1+);拒绝降级到弱算法")
    return hashlib.scrypt(plain.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=dklen)


def hash_password(plain):
    """Plaintext -> a record safe to persist (includes salt and parameters). The plaintext itself is **never returned, never persisted**."""
    text = str(plain or "")
    if not text:
        raise ValueError("密码不能为空")
    salt = os.urandom(SALT_BYTES)
    digest = _derive(text, salt, N, R, P, DKLEN)
    return {
        "algo": ALGO,
        "salt": salt.hex(),
        "hash": digest.hex(),
        "n": N, "r": R, "p": P, "dklen": DKLEN,
    }


def verify_password(plain, record):
    """Verify. **Constant-time comparison** (`hmac.compare_digest`) -- an
    early-exit byte comparison would leak, through timing, that "the
    first few bytes were right," which is effectively a byte-by-byte
    progress bar for brute-forcing.

    A malformed record / unrecognized algorithm both resolve to False,
    **never raise**: raising on the login path would turn "this user's
    record is corrupt" into a 500, and the difference between a 500 and
    a 401 is itself an enumerable oracle.
    """
    if not isinstance(record, dict) or record.get("algo") != ALGO:
        return False
    try:
        salt = bytes.fromhex(str(record["salt"]))
        expected = bytes.fromhex(str(record["hash"]))
        digest = _derive(str(plain or ""), salt,
                         int(record.get("n", N)), int(record.get("r", R)),
                         int(record.get("p", P)), int(record.get("dklen", DKLEN)))
    except ScryptUnavailable:
        raise
    except Exception:  # noqa: BLE001  a corrupt record means verification fails, not a crash
        return False
    return hmac.compare_digest(digest, expected)


def selftest():
    ok = []

    def chk(desc, cond, got=None):
        ok.append(bool(cond))
        print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))

    rec = hash_password("correct horse battery staple")
    chk("正确密码通过", verify_password("correct horse battery staple", rec))
    chk("错误密码不通过", not verify_password("wrong", rec))
    chk("空密码不通过", not verify_password("", rec))

    blob = str(rec)
    chk("记录里不含明文", "correct horse" not in blob)
    chk("记录带盐", len(rec["salt"]) == SALT_BYTES * 2)
    chk("记录带参数(便于日后调高成本而不锁人)",
        {"n", "r", "p", "dklen"} <= set(rec))

    other = hash_password("correct horse battery staple")
    chk("同一密码两次派生的 hash 不同(盐生效)", other["hash"] != rec["hash"])
    chk("但两者都能校验通过", verify_password("correct horse battery staple", other))

    chk("残缺记录 → False 而非抛", verify_password("x", {"algo": "scrypt"}) is False)
    chk("未知算法 → False", verify_password("x", {"algo": "md5", "salt": "00", "hash": "00"}) is False)
    chk("非 dict → False", verify_password("x", None) is False)

    try:
        hash_password("")
        empty_rejected = False
    except ValueError:
        empty_rejected = True
    chk("空密码不许落盘", empty_rejected)

    print(f"\npassword selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


if __name__ == "__main__":
    import sys
    sys.exit(0 if selftest() else 1)
