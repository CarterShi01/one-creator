#!/usr/bin/env python3
"""dumper · dump_bundle — 私域侧:把 team 资源 bundle 推到 bus 第三分支(`bundles`)。

`team/materialize/serve/build_bundle.py` 已经把各手的 apply 所需打成自足、secret-free、内容哈希
版本的 bundle(`team/.gen/bundles/<hand>.{tar.gz,manifest.json}`)——本文件零改动它,只新增一个
**消费**它产物的推送脚本,把 bundle 送到北京公网机能拉到的地方(见
`docs/design/team-memory-bus-sync.md` §5)。

**为什么不能像 `dump.py` 那样无条件覆盖式推**:bundle 是二进制,`build_bundle.py` 产的 `tar.gz`
**不是字节确定的**(同一内容两次构建 sha256 不同,但 `manifest.json` 的 `version` = 内容哈希恒定,
已实测)。按字节/mtime/etag 判变会导致每轮无条件重传数百 KB 二进制并在远端堆悬挂对象——
本文件只按 `manifest.version` 判断"要不要推"。

用法:
    python3 dumper/dump_bundle.py --dry-run          # 只看会不会推,不碰 bus
    python3 dumper/dump_bundle.py --selftest         # 纯函数验证判变逻辑,不需要真实 git/网络
    python3 dumper/dump_bundle.py --bus <path>       # 真推(bundles 分支须已存在,同 brain/cockpit 的假设)
    python3 dumper/dump_bundle.py --bus <path> --no-push   # 只写工作副本,不推

**覆盖式推送**(同 `dump.py` 的 `brain` 分支纪律):`commit --amend` + `push --force-with-lease`,
`bundles` 分支历史恒为 1 个 commit。假设该分支已存在(和 `brain`/`cockpit` 一样,由 bus 初始化时
一次性建好,不在本脚本职责内)。
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _bootstrap  # noqa: E402
import admission  # noqa: E402

BRANCH = "bundles"
HANDS = ("cc", "codex")
BUNDLES_DIR = os.path.join(_bootstrap.REPO, "team", ".gen", "bundles")
DEFAULT_BUS = os.path.join(os.path.dirname(_bootstrap.REPO), "oc-cockpit-bus")


def _git(bus, *args, check=True):
    # 同 dump.py:bus 上的文件必须字节稳定,行尾转换不能随宿主 git 配置漂移。
    r = subprocess.run(["git", "-C", bus, "-c", "core.autocrlf=false", *args],
                       capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} 失败:{(r.stderr or r.stdout).strip()[:300]}")
    return (r.stdout or "").strip()


def _read_json(path):
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def needs_push(local_manifest, remote_manifest):
    """版本判变(纯函数,供 selftest 离线验证):

    · 本地没有 manifest(`build_bundle.py` 还没跑过)→ 没什么好推的,`False`。
    · 远端 manifest 不存在(第一次推)→ `True`。
    · 否则按 `version`(内容哈希)是否相同判断——不用字节/mtime/etag,理由见模块 docstring。
    """
    if local_manifest is None:
        return False
    if remote_manifest is None:
        return True
    return local_manifest.get("version") != remote_manifest.get("version")


def _remote_manifest(bus, hand):
    """读 bus 上 `bundles` 分支现有的 manifest(尚未 fetch 过 / 分支不存在 / 文件不存在 → None)。"""
    if not os.path.isdir(os.path.join(bus, ".git")):
        return None
    _git(bus, "fetch", "-q", "origin", BRANCH, check=False)
    blob = _git(bus, "show", f"origin/{BRANCH}:bundles/{hand}.manifest.json", check=False)
    if not blob:
        return None
    try:
        return json.loads(blob)
    except ValueError:
        return None


def ensure_branch(bus):
    """把 bus 工作副本切到 `bundles` 分支。

    单拿出来是因为它**不能只在写 bundle 时才做**:`write_admission` 也往
    `bundles/` 写,若当时工作副本停在 `brain` 分支,那个文件就会被写进 brain 的工作区,
    而 `push()` 的 `git add bundles` + `--amend` 会直接**改掉 brain 分支的提交**。
    两条流共用同一个 checkout,分支状态就是共享可变状态 —— 必须每次显式坐回去。
    """
    if not os.path.isdir(os.path.join(bus, ".git")):
        raise RuntimeError(f"不是 git 工作副本:{bus}")
    if _git(bus, "rev-parse", "--abbrev-ref", "HEAD") != BRANCH:
        _git(bus, "checkout", "-f", BRANCH)


def write(bus, hand, bundles_dir):
    """把 `<hand>.tar.gz` + `<hand>.manifest.json` 写进 bus 工作副本的 `bundles` 分支。"""
    ensure_branch(bus)
    dest = os.path.join(bus, "bundles")
    os.makedirs(dest, exist_ok=True)
    for ext in ("tar.gz", "manifest.json"):
        shutil.copy2(os.path.join(bundles_dir, f"{hand}.{ext}"), os.path.join(dest, f"{hand}.{ext}"))
    return dest


def write_admission(bus, admission_path):
    """把未撤销 key 的 hash 清单写进 `bundles/admission.json`(公网端点服务据此校验请求)。

    ⚠ **它必须与 bundle 是否变化无关地推**。曾经它被 `main()` 里的 `wrote_any` 守着,
    后果是:`admission.py revoke` 撤销一把 key 后,若恰好没有任何 bundle 变化,
    新清单**永远推不上去** —— 被撤销的 key 在公网依然有效。撤销失效是安全事故,
    而不是同步延迟。清单本身只有几百字节,每轮无条件写一次的代价可忽略。
    """
    ensure_branch(bus)
    dest_dir = os.path.join(bus, "bundles")
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, "admission.json")
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(admission.export_public(path=admission_path), f, ensure_ascii=False, indent=2)
        f.write("\n")
    return dest


def push(bus):
    """覆盖式推送:amend + force-with-lease,历史恒为 1 个 commit。"""
    _git(bus, "add", "bundles")
    if not _git(bus, "status", "--porcelain", check=False):
        return "no-change"
    _git(bus, "commit", "--amend", "-q", "--date=now", "-m",
         "chore(bundles): team 资源 bundle 快照(私域 dump_bundle,覆盖式单提交)")
    _git(bus, "push", "--force-with-lease", "-q", "origin", BRANCH)
    return _git(bus, "rev-parse", "--short", BRANCH)


def sync_hand(bus, hand, bundles_dir=BUNDLES_DIR, dry_run=False):
    """单只手的判变 + 写入(不推送,推送在 `main()` 里所有手写完之后统一做一次)。"""
    local_manifest = _read_json(os.path.join(bundles_dir, f"{hand}.manifest.json"))
    if local_manifest is None:
        return {"hand": hand, "action": "skip", "reason": "本地没有 manifest(build_bundle.py 未跑过)"}

    remote_manifest = _remote_manifest(bus, hand)
    if not needs_push(local_manifest, remote_manifest):
        return {"hand": hand, "action": "skip", "reason": "version 未变",
                "version": local_manifest.get("version")}

    if dry_run:
        return {"hand": hand, "action": "would-push", "version": local_manifest.get("version")}

    write(bus, hand, bundles_dir)
    return {"hand": hand, "action": "written", "version": local_manifest.get("version")}


def selftest():
    """纯函数验证 `needs_push` 的判变逻辑——不碰真实 git/网络。"""
    ok, fail = 0, []

    def chk(name, cond):
        nonlocal ok
        if cond:
            ok += 1
        else:
            fail.append(name)

    chk("本地无 manifest → 不推", needs_push(None, None) is False)
    chk("本地无 manifest(远端有)→ 仍不推", needs_push(None, {"version": "abc"}) is False)
    chk("远端不存在 → 推", needs_push({"version": "abc"}, None) is True)
    chk("version 相同 → 不推", needs_push({"version": "abc"}, {"version": "abc"}) is False)
    chk("version 不同 → 推", needs_push({"version": "abc"}, {"version": "xyz"}) is True)

    print(f"dump_bundle selftest: {ok} 过 · {len(fail)} 败")
    for f in fail:
        print(f"  ✗ {f}")
    return not fail


def main(argv=None):
    ap = argparse.ArgumentParser(description="OPC Cockpit team 资源 bundle 推送(bus 第三分支)")
    ap.add_argument("--bus", default=DEFAULT_BUS)
    ap.add_argument("--bundles-dir", default=BUNDLES_DIR)
    ap.add_argument("--admission-path", default=admission.DEFAULT_PATH)
    ap.add_argument("--hand", choices=HANDS, default=None, help="默认全部")
    ap.add_argument("--dry-run", action="store_true", help="只看会不会推,不碰 bus")
    ap.add_argument("--no-push", action="store_true", help="写工作副本但不推送")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return 0 if selftest() else 1

    hands = [a.hand] if a.hand else list(HANDS)
    results = [sync_hand(a.bus, h, bundles_dir=a.bundles_dir, dry_run=a.dry_run) for h in hands]

    if not a.dry_run:
        # 无条件写准入清单:它与 bundle 是否变化无关(撤销不能被 bundle 判变绑架)。
        # push() 内部有 no-change 短路,没变化就不会白推。
        write_admission(a.bus, a.admission_path)
        if not a.no_push:
            pushed = push(a.bus)
            for r in results:
                if r["action"] == "written":
                    r["action"] = "pushed"
            results.append({"push": pushed})

    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
