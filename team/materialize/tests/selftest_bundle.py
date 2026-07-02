#!/usr/bin/env python3
"""selftest_bundle.py — 分发层回归门(ADR 0055 验收门①/③/⑤)。

离线自证:build_bundle 产出的 bundle 经其根 applier 落到隔离 HOME,与"有 repo 直接 apply"
产出的手侧终态**逐字节一致**(归一化 OC_CC_HOME 绝对路径后;版本戳 sha 合法不同 = repo-git vs bundle-hash)。
= "绝不为远程改本地" + "同一 applier 同一输入" 的机器证明。sandbox 无 claude → 两侧同样跳过 plugin-install。
"""
import os
import re
import subprocess
import sys
import tarfile
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
_MZ = os.path.dirname(_HERE)
_TEAM = os.path.dirname(_MZ)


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
    """settings.json 里内嵌 OC_CC_HOME 绝对路径 → 占位符(两侧 HOME 不同,非配置差异)。"""
    sp = os.path.join(home, "settings.json")
    if os.path.isfile(sp):
        s = open(sp, encoding="utf-8").read().replace(home, "__HOME__")
        open(sp, "w", encoding="utf-8").write(s)


def main():
    fails = []
    # 1) build bundle
    r = subprocess.run([sys.executable, os.path.join(_MZ, "serve", "build_bundle.py"), "--hand", "cc"],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        print("✗ build_bundle 失败:\n" + r.stderr[-500:]); sys.exit(1)
    bundle = os.path.join(_TEAM, ".gen", "bundles", "cc.tar.gz")
    assert os.path.isfile(bundle), "bundle 未产出"
    print("✓ build_bundle cc")

    # 2) repo-apply vs bundle-apply → 逐字节(排 harness-version)
    ha = tempfile.mkdtemp(); hb = tempfile.mkdtemp()
    try:
        _apply_repo(ha)
        _apply_bundle(hb, bundle)
        _normalize(ha); _normalize(hb)
        # 排除:harness-version(repo-git vs bundle-hash,合法)+ .claude.json(claude CLI 自身
        # 每目录随机 machineID/userID,非 OC 物化产物)。逐字节门只管 OC 的 agents/commands/hooks/settings。
        diff = subprocess.run(["diff", "-r", "--exclude=harness-version", "--exclude=.claude.json",
                               "--exclude=backups", ha, hb], capture_output=True, text=True)
        na = sum(len(f) for _, _, f in os.walk(ha))
        nb = sum(len(f) for _, _, f in os.walk(hb))
        if diff.returncode == 0:
            print(f"✓ 逐字节门:bundle-apply == repo-apply(config 全同,{na}={nb} 文件)")
        else:
            fails.append("逐字节门 FAIL:\n" + diff.stdout[:800])
        # 3) 版本戳:bundle 侧应 = 内容哈希(非空、非 git SHA 形态)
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
