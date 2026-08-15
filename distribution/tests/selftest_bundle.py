#!/usr/bin/env python3
"""The regression gate for the distribution layer.

Offline proof: applying a bundle build_bundle produces, through its own root
applier, into an isolated HOME, is byte-identical to applying with a real repo
checkout (after normalizing the absolute HOME path; the version stamp legally
differs, repo-git SHA versus bundle content hash). This is the machine proof of
"never change local behaviour for the sake of remote" and "same applier, same
input". With no claude CLI in the sandbox, both sides equally skip plugin
install.
"""
import os
import re
import subprocess
import sys
import tarfile
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
_DISTRIBUTION = os.path.dirname(_HERE)
_REPO = os.path.dirname(_DISTRIBUTION)
_TEAM = os.path.join(_REPO, "team")
_MZ = os.path.join(_TEAM, "materialize")


def _apply_repo(home):
    env = dict(os.environ, OC_CC_HOME=home, CLAUDE_CONFIG_DIR=home, TEAM_DIR=os.path.join(_TEAM))
    subprocess.run(["bash", os.path.join(_MZ, "compile", "cc", "apply.sh")],
                   env=env, capture_output=True, text=True, timeout=120)


def _apply_bundle(home, bundle_tar):
    with tempfile.TemporaryDirectory() as d:
        with tarfile.open(bundle_tar) as t:
            t.extractall(d)
        env = dict(os.environ, OC_CC_HOME=home, CLAUDE_CONFIG_DIR=home)
        subprocess.run(["bash", os.path.join(d, "apply.sh")],
                       env=env, capture_output=True, text=True, timeout=120)


def _normalize(home):
    """Replace the absolute OC_CC_HOME path embedded in settings.json with a
    placeholder: the two sides' HOME differ, which is not a real configuration
    difference."""
    sp = os.path.join(home, "settings.json")
    if os.path.isfile(sp):
        s = open(sp, encoding="utf-8").read().replace(home, "__HOME__")
        open(sp, "w", encoding="utf-8").write(s)


def main():
    fails = []
    # 1) build bundle
    r = subprocess.run([sys.executable, os.path.join(_DISTRIBUTION, "bundle", "build_bundle.py"), "--hand", "cc"],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        print("✗ build_bundle 失败:\n" + r.stderr[-500:]); sys.exit(1)
    bundle = os.path.join(_TEAM, ".gen", "bundles", "cc.tar.gz")
    assert os.path.isfile(bundle), "bundle 未产出"
    print("✓ build_bundle cc")

    # 2) repo-apply vs bundle-apply, byte for byte, excluding the version stamp
    ha = tempfile.mkdtemp(); hb = tempfile.mkdtemp()
    try:
        _apply_repo(ha)
        _apply_bundle(hb, bundle)
        _normalize(ha); _normalize(hb)
        # Excluded: the version stamp (legally different) and .claude.json, whose
        #   machineID/userID are randomized per directory by the CLI itself, not an
        #   OC materialization artifact. The byte-for-byte gate governs only OC's
        #   own agents/commands/hooks/settings.
        diff = subprocess.run(["diff", "-r", "--exclude=harness-version", "--exclude=.claude.json",
                               "--exclude=backups", ha, hb], capture_output=True, text=True)
        na = sum(len(f) for _, _, f in os.walk(ha))
        nb = sum(len(f) for _, _, f in os.walk(hb))
        if diff.returncode == 0:
            print(f"✓ 逐字节门:bundle-apply == repo-apply(config 全同,{na}={nb} 文件)")
        else:
            fails.append("逐字节门 FAIL:\n" + diff.stdout[:800])
        # 3) the version stamp on the bundle side should be a content hash, not a git SHA
        vb = os.path.join(hb, "oc", "harness-version")
        import json
        if os.path.isfile(vb):
            sha = (json.load(open(vb)) or {}).get("sha", "")
            if sha and re.fullmatch(r"[0-9a-f]{12}", sha):
                print(f"✓ bundle 版本戳 = 内容哈希 {sha}(session-start 漂移检测据此)")
            else:
                fails.append(f"bundle 版本戳非内容哈希形态:{sha!r}")
        else:
            fails.append("bundle apply 未写版本戳")
    finally:
        subprocess.run(["rm", "-rf", ha, hb])

    if fails:
        print("\n".join("✗ " + f for f in fails)); sys.exit(1)
    print("\n== bundle 分发层 sound(ADR 0055:client-server 逐字节一致 + 内容哈希版本)==")


if __name__ == "__main__":
    main()
