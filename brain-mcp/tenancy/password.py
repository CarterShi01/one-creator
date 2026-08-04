"""brain-mcp · tenancy/password — 密码派生与校验(scrypt,纯 stdlib)。

## 为什么不能沿用 `cockpit/panel/src/session.ts` 的那把

那边的 `sameSecret()` 是 **sha256 定长比较**,给"校验一个已在 env 里的明文"用的 ——
单用户时密码根本没有存储,所以不存在存储强度问题。

有了用户表之后就存在了:落盘的东西必须假设有一天会被读走。sha256 是**为速度设计**的,
对着一份 hash 爆破口令是 GPU 上的日常;而 scrypt 带**内存硬度**,同样的硬件慢好几个数量级。

## 参数

`n=16384, r=8, p=1, dklen=32` —— RFC 7914 的交互式登录档位。
参数**逐条落进记录里**,不写死在代码里:以后调高成本时,老记录仍能按自己的参数校验,
不需要一次性强制所有人改密码(那是最容易把人锁在门外的迁移)。

⚠️ CPython 的 `hashlib.scrypt` 需要 OpenSSL 1.1+;缺失时 `hashlib` 不导出该符号。
本模块**不做静默降级到 sha256** —— 那等于在不知情的情况下把强度降回去。
缺失就抛,由部署方去补 OpenSSL。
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
    """运行环境的 hashlib 没有 scrypt。**不降级**,见模块 docstring。"""


def _derive(plain, salt, n, r, p, dklen):
    if not hasattr(hashlib, "scrypt"):
        raise ScryptUnavailable("hashlib.scrypt 不可用(需 OpenSSL 1.1+);拒绝降级到弱算法")
    return hashlib.scrypt(plain.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=dklen)


def hash_password(plain):
    """明文 → 可落盘的记录(含盐与参数)。明文本身**永不返回、永不落盘**。"""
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
    """校验。**恒定长比较**(`hmac.compare_digest`)—— 按字节早退会把"前几位对了"
    从耗时上泄漏出去,那等于给爆破一个逐位的进度条。

    记录残缺 / 算法不认识 → 一律 False,**不抛**:登录路径上抛异常会把
    "这个用户的记录坏了"变成 500,而 500 与 401 的区别本身就是一个可枚举的 oracle。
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
    except Exception:  # noqa: BLE001  记录坏了 = 校验不通过,不是崩溃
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
