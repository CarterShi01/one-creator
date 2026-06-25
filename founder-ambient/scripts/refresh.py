#!/usr/bin/env python3
"""refresh.py — 采集→归约 runner(observed pipeline:sources → snapshots → derived)。

骑 Hermes cron(`--no-agent --script`,同 oc-reflux-reflect.py / ADR 0019),零 LLM。
对 manifest 里每个 kind=observed 的 domain:按 sources 选 adapter → collect 原始 snapshot →
reduce 成 derived/<domain>.amb.yaml → 校验对应 schema。adapter 抛 NotConfigured = skip(预期)。

不跑通的边界:账号/采集件缺 → 整条 domain skip 并打印 ⏭,结构仍在。
用法:python founder-ambient/scripts/refresh.py [--domain portfolios] [--dry]
"""
from __future__ import annotations
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib
from _lib import NotConfigured
sys.path.insert(0, str(Path(__file__).resolve().parent / "adapters"))
import adapters


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def reduce_to_state(domain: str, snapshot: dict) -> dict:
    """raw snapshot → derived state(满足 <domain>.schema)。

    真实归约逻辑按 domain 展开(beancount inventory→positions 等);此处给出可校验骨架,
    把 as_of 写上、保留 _raw 证据。真实账号接上后在各 domain 分支补字段。
    """
    base = {"as_of": _now(), "_raw_provider": snapshot.get("provider")}
    if domain == "portfolios":
        base.update({"base_currency": "CNY", "positions": [], "exposure": {}})
    elif domain == "workspaces":
        base.update({"machines": [], "services": []})
    return base


def run(only: str | None, dry: bool) -> int:
    domains = _lib.domains()
    done, skipped = 0, 0
    for name, spec in domains.items():
        if only and name != only:
            continue
        if spec.get("kind") != "observed":
            continue
        sources = [_lib.load_yaml(_lib.rel(s)) for s in spec.get("sources", [])]
        try:
            if not sources:
                raise NotConfigured("无 sources 声明")
            src = sources[0]
            provider = src.get("provider") or (src.get("collectors") or [{}])[0].get("provider")
            adapter_cls = adapters.REGISTRY.get(provider)
            if adapter_cls is None:
                raise NotConfigured(f"provider '{provider}' 无 adapter(host-probe 待内联)")
            snapshot = adapter_cls().collect(src)
            if not dry:
                _lib.save_yaml(_lib.rel(f"snapshots/{name}.snapshot.yaml"), snapshot)
            state = reduce_to_state(name, snapshot)
            errs = _lib.validate(state, _lib.load_schema(name.rstrip("s")))
            if errs:
                print(f"❌ {name}: derived 不合 schema\n   " + "\n   ".join(errs))
                continue
            if not dry:
                _lib.save_yaml(_lib.rel(spec["state"]), state)
            print(f"✅ {name}: refreshed (provider={provider})")
            done += 1
        except NotConfigured as e:
            print(f"⏭  {name}: skip — {e}")
            skipped += 1
    print(f"\n== refresh: {done} refreshed, {skipped} skipped ==")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="founder-ambient observed refresh")
    ap.add_argument("--domain", help="只刷某个 domain")
    ap.add_argument("--dry", action="store_true", help="不写文件")
    a = ap.parse_args()
    return run(a.domain, a.dry)


if __name__ == "__main__":
    sys.exit(main())
