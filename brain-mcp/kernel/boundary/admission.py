#!/usr/bin/env python3
"""brain-mcp · kernel/boundary/admission — 公网网关的准入 key 管理(ADR 0064:应用层准入)。

tailnet 原本提供的是**网络层**准入;端点搬上公网后,`secret-free` 撑不住独木桥,
必须换一个应用层等价物——这里就是那把钥匙的私域侧管理。

私域侧只维护一份**准入清单,只存 key 的 sha256,不存明文**——泄漏这份台账也换不回可用 key。
明文只在 `generate()` 的返回值里出现这一次,之后不可复现;交给要用它的人走带外渠道(不进版本库)。

清单默认落 `brain-mcp/kernel/boundary/.state/admission_keys.json`(机器本地状态,不进版本库 ——
见 `brain-mcp/.gitignore` 的 `.state/` 规则)。

⚠ 路径由 `DEFAULT_PATH = os.path.join(_HERE, ".state", ...)` 给出,**跟着本模块走**。
  2026-07-28 从 `dumper/` 搬到边界层时,那份清单文件必须一并搬 —— 否则读不到
  会让 `export_public()` 返回空列表,`GET /admission` 依然 **200**,而每只手都拿 401。
  (最坏的一种失败:不报错,只是谁都进不来;而 401 会让人去查自己的 token、查错方向。)

★ 下发链路(2026-07-26,ADR 0072 终态):公网网关穿隧道直接来要 ——
    `GET <brain>/admission` → brain-mcp/app/http/admission_routes.py → 本模块 export_public()
旧链路是 `dump_bundle.py` 推上 bus 的 `bundles/admission.json`,网关再 git fetch 读——
那是隧道之前“公网够不到私域”时的办法,已退役。
**影响到你的只有一点:`revoke` 现在最坏 60 秒生效(网关侧缓存),旧链路要等 10 分钟 cron。**

用法:
    python3 brain-mcp/kernel/boundary/admission.py generate <label>   # 打印一次性明文 token,仅此一次可见
    python3 brain-mcp/kernel/boundary/admission.py revoke <label>
    python3 brain-mcp/kernel/boundary/admission.py list
    python3 brain-mcp/kernel/boundary/admission.py export             # 未撤销 key 的 hash 清单(= /admission 返回的那份)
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
    """生成一把新 key,返回**明文**(仅此一次可见)。清单里只落它的 hash。

    ★ 实施计划 W1:`user` 是这把 key 代表**谁**。它是整个用户维度在"手"这一侧的载体 ——
      手不需要登录、也不该有第二套账号,token 本身就是身份。
      `label` 保持原义(人读的机器名),`engine` 记引擎(cc/codex),供座舱「我的手」展示。

    `user=None` 仍然允许(单用户存量 / bootstrap),此时该 key 是"未归属"的 ——
    `export_public()` 会把它标成 legacy,由公网侧决定怎么处置。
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
    """按 label 撤销(标 `revoked`,不物理删除,留痕)。返回是否命中未撤销的记录。"""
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
    """清单(不含明文,只有 label/hash/issued_at/revoked)。"""
    return _load(path)


def export_public(path=DEFAULT_PATH):
    """未撤销 key 的清单 —— `brain-mcp/app/http/admission_routes.py` 的 `GET /admission` 发的就是它。

    ## 双形状下发(实施计划 W1)—— 为了消掉部署顺序风险

    `keys`       旧形状,纯 hash 字符串数组。**保留**。
    `principals` 新形状,`[{"h": <hash>, "u": <user|"">, "e": <engine|"">}]`。

    为什么两份都发而不是直接换掉:公网网关与私域大脑**不会同时发版**(一个在暴露机、
    一个在核心机)。只发新形状 → 老网关拿到一堆对象、`Set<string>` 比对全不中 →
    **全员 401**。只发旧形状 → 新网关拿不到 user。两份都发,两个方向的版本差都能跑,
    多出的字节是一个 hash 数组的量级。

    等两侧都升上去之后再删 `keys` —— 那是一次独立的、可回滚的收窄。

    (史:旧链路是 `dump_bundle.py` 推上 bus 的 `bundles/admission.json`。
     ADR 0072 终态改走隧道后那条链路退役,脚本已于 2026-07-28 删除。)
    """
    live = [e for e in _load(path) if not e.get("revoked")]
    return {
        "keys": [e["hash"] for e in live],
        "principals": [{"h": e["hash"], "u": e.get("user") or "", "e": e.get("engine") or ""}
                       for e in live],
    }


def resolve(token, path=DEFAULT_PATH):
    """明文 token → `{"user":…, "label":…, "engine":…}`,未命中/已撤销 → None。

    私域侧自用(公网侧有同构实现在 `cockpit/shared/admission.ts`)。
    """
    h = _hash(token)
    for e in _load(path):
        if e.get("hash") == h and not e.get("revoked"):
            return {"user": e.get("user") or "", "label": e.get("label") or "",
                    "engine": e.get("engine") or ""}
    return None


def list_for_user(user, path=DEFAULT_PATH):
    """某个用户名下的手(不含 hash —— 台账页不需要它,少一处泄漏面)。"""
    return [{"label": e.get("label"), "engine": e.get("engine") or "",
             "issued_at": e.get("issued_at"), "last_seen": e.get("last_seen"),
             "revoked": bool(e.get("revoked"))}
            for e in _load(path) if (e.get("user") or "") == str(user or "")]


def revoke_for_user(label, user, path=DEFAULT_PATH):
    """按 (label, user) 撤销 —— 撤不掉别人的手。

    ★ 与 `revoke(label)` 的差别是刻意的:那个是**运维**入口(命令行,创始人手动跑),
      这个是**产品**入口(座舱「我的手」页,任何用户点)。产品入口必须带归属校验,
      否则一个用户能撤掉另一个用户的机器。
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
    """记一次使用时间(座舱「我的手」的 `last_seen`)。**永不抛** —— 它是可观测性,
    不该带停真实调用。写失败就当没记。"""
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
    """校验一个明文 token 是否有效(未撤销)。公网端点服务(`oc-cockpit`)应实现同构逻辑
    ——它拿到的是 §4 里 `export_public()` 产的 hash 清单,校验时对请求带来的 token 现算 hash 再比对,
    不需要、也不应该拿到明文。"""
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

    # ── 实施计划 W1:token 带用户(独立台账,不打扰上面那组的前提)────────────
    with tempfile.TemporaryDirectory() as tmp2:
        path = os.path.join(tmp2, "keys.json")
        legacy = generate("legacy-hand", path=path)                       # 无 user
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
