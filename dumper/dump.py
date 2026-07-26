#!/usr/bin/env python3
"""dumper · dump — M1a:读真相源 → `brain/latest.json` → 覆盖式推 bus 的 `brain` 分支。

用法:
    python3 dumper/dump.py --dry-run          # 只打印快照(裸 host 也能跑)
    python3 dumper/dump.py --selftest         # 自检
    python3 dumper/dump.py --bus <path>       # 写进 bus 工作副本并覆盖式推送
    python3 dumper/dump.py --bus <path> --no-push   # 只写文件,不推

**覆盖式推送**(ADR 0063):`commit --amend` + `push --force-with-lease`,
`brain` 分支历史恒为 1 个 commit,仓库大小 O(1)。不用定期 squash——
那是运维负担且终会被忘掉(同型于 ADR 0059 的 gateway_scrape 死件)。

git 的 commit 时间**天然就是数据新鲜度**,不需要额外心跳。
"""
import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _bootstrap  # noqa: E402  引导 sys.path
import snapshot  # noqa: E402

BRANCH = "brain"
RELPATH = os.path.join("brain", "latest.json")
DEFAULT_BUS = os.path.join(os.path.dirname(_bootstrap.REPO), "oc-cockpit-bus")


def _git(bus, *args, check=True):
    # `-c core.autocrlf=false`:bus 上的文件必须**字节稳定** —— 覆盖式推送 + force-with-lease
    # 的前提就是同内容产生同字节。行尾转换由宿主 git 配置决定,会让行为随机器漂移:
    # 实测过 autocrlf=true 的开发机上,刚写完的文件立刻被 git 视为“已修改”,
    # 连带另一条流的 `git checkout` 直接报错。
    r = subprocess.run(["git", "-C", bus, "-c", "core.autocrlf=false", *args],
                       capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} 失败:{(r.stderr or r.stdout).strip()[:300]}")
    return (r.stdout or "").strip()


def write(bus, snap):
    """写进 bus 工作副本的 brain 分支。"""
    if not os.path.isdir(os.path.join(bus, ".git")):
        raise RuntimeError(f"不是 git 工作副本:{bus}")
    cur = _git(bus, "rev-parse", "--abbrev-ref", "HEAD")
    if cur != BRANCH:
        _git(bus, "checkout", "-f", BRANCH)
    p = os.path.join(bus, RELPATH)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return p


def push(bus):
    """覆盖式推送:amend + force-with-lease,历史恒为 1 个 commit。

    注:`generated_at` 每轮都变,所以**实际上每轮都会真推一次**——这是刻意的:
    ADR 0062 用 **commit 时间当数据新鲜度/liveness**,不推就等于探头看起来死了。
    下面的 no-change 短路只在极端情况(时间戳都没动)兜底。
    仓库不因此膨胀:历史恒为 1 个 commit,旧对象悬挂后由 GitHub gc 回收。

    ⚠ `--date=now` 不能省:`--amend` 默认**保留原 author date**,而 `git log` 默认
    显示的恰恰是 author date。不加它的话,bus 上看到的永远是**第一次**推送的时间
    —— 实测过:推了新快照后 `git log` 仍显示一天前。那恰好是本仓最忌讳的
    “以为在感知、其实探头死了”(ADR 0059 `gateway_scrape` 同型)。
    """
    _git(bus, "add", RELPATH)
    if not _git(bus, "status", "--porcelain", check=False):
        return "no-change"
    _git(bus, "commit", "--amend", "-q", "--date=now", "-m",
         "chore(brain): 状态快照(私域 dumper,覆盖式单提交)")
    _git(bus, "push", "--force-with-lease", "-q", "origin", BRANCH)
    n = _git(bus, "rev-list", "--count", f"refs/heads/{BRANCH}")
    if n != "1":
        print(f"⚠ brain 分支有 {n} 个 commit,覆盖式推送应恒为 1 —— 请查", file=sys.stderr)
    return _git(bus, "rev-parse", "--short", BRANCH)


def main(argv=None):
    ap = argparse.ArgumentParser(description="OPC Cockpit 状态流 dumper(M1a)")
    ap.add_argument("--bus", default=DEFAULT_BUS, help=f"bus 工作副本路径(默认 {DEFAULT_BUS})")
    ap.add_argument("--board", default=None)
    ap.add_argument("--since", type=int, default=0, help="事件游标")
    ap.add_argument("--dry-run", action="store_true", help="只打印快照,不碰 bus")
    ap.add_argument("--no-push", action="store_true", help="写文件但不推送")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return 0 if snapshot.selftest() else 1

    # ack:apply.py 应用过的意图 id 从这里回到快照,面板据此把"已提交"翻成"已应用"
    try:
        import apply as A
        applied = A.load_state().get("applied") or []
    except Exception:
        applied = []

    snap = snapshot.build(board=a.board, since_event_id=a.since, applied_intents=applied)

    if a.dry_run:
        print(json.dumps(snap, ensure_ascii=False, indent=2))
        dead = [k for k, v in snap["sources"].items() if not v["ok"]]
        if dead:
            print(f"\n· 失联的源({len(dead)}/{len(snap['sources'])}):{', '.join(dead)}",
                  file=sys.stderr)
        return 0

    p = write(a.bus, snap)
    print(f"写入 {p}")
    if not a.no_push:
        print(f"推送 {BRANCH}: {push(a.bus)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
