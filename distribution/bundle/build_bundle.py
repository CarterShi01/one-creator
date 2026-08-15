#!/usr/bin/env python3
"""distribution/bundle/build_bundle.py — 把目标 apply 所需打成自足 bundle(ADR 0055 §2/§3)。

bundle 契约:自足(含该手 applier + 其读的全部声明/materialize 源)、不引用 repo 路径、secret-free。
远端(repo-less)手 `oc join` 从脑拉此 bundle,解包后跑根 apply.sh,产出与"有 repo 直接 apply"**逐字节一致**
(同一 applier 代码 + 同一输入)。version = 内容哈希(与 repo git SHA 解耦:制品变才变,`oc sync` 天然 no-op)。

用法:python3 distribution/bundle/build_bundle.py [--hand cc|codex] [--out <dir>]
产物:<out>/<hand>.tar.gz + <out>/<hand>.manifest.json(默认 out = team/.gen/bundles)
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys
import tarfile

_HERE = os.path.dirname(os.path.abspath(__file__))          # distribution/bundle
_DISTRIBUTION = os.path.dirname(_HERE)                      # distribution
_REPO = os.path.dirname(_DISTRIBUTION)                      # repository root
_TEAM = os.path.join(_REPO, "team")                       # Team source owner
_MZ = os.path.join(_TEAM, "materialize")                  # transitional Team compiler
_RUNNER = os.path.join(_REPO, "runner")                    # first-party runtime source

# bundle 收哪些(apply 所需的声明 + materialize 源;排除 reference/.gen/serve/client/tests = bundle 不需)。
_TEAM_INCLUDE = ["core"]                                    # 声明层(roster/resources/commands/skills/labels/roles/hands)
_MZ_INCLUDE = ["__init__.py", "api.py",                     # 门
               "model", "state",                            # model(resolve/assemble/check 合并)+ 运行态
               "compile"]                                   # compile 侧(含 views + 各手 applier + hooks + _shared)
_MZ_EXCLUDE_DIRS = {"serve", "client", "tests", "install", "__pycache__"}
# 真凭证/本地敏感文件的精确模式(非名字含 "secret" 的声明文档 —— secret-scan.md 是 skill,不是密)。
_SECRET_RE = re.compile(
    r'(\.credentials\.json$|(^|/)\.env$|\.env\.|(^|/)id_rsa|\.pem$|\.key$|\.local\.(ya?ml|md|json|sh|conf)$)')


def _iter_files(root):
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in _MZ_EXCLUDE_DIRS and d != "__pycache__"]
        for f in fn:
            if f.endswith(".pyc"):
                continue
            yield os.path.join(dp, f)


def _collect():
    """→ [(arcname, abspath)] bundle 里的文件清单(arcname 以 team/ 打头,repo-less 可解)。"""
    items = []
    for sub in _TEAM_INCLUDE:
        base = os.path.join(_TEAM, sub)
        for p in _iter_files(base):
            items.append((os.path.join("team", os.path.relpath(p, _TEAM)), p))
    for entry in _MZ_INCLUDE:
        ap = os.path.join(_MZ, entry)
        if os.path.isfile(ap):
            items.append((os.path.join("team", "materialize", entry), ap))
        elif os.path.isdir(ap):
            for p in _iter_files(ap):
                items.append((os.path.join("team", os.path.relpath(p, _TEAM)), p))
    # Runner 是顶层一等运行时，不属于 Team compiler；bundle 仍负责运输它。
    # arcname 保持顶层 runner/，apply wrapper 用 OC_RUNNER_SOURCE 显式交给 bootstrap。
    if os.path.isdir(_RUNNER):
        for p in _iter_files(_RUNNER):
            items.append((os.path.join("runner", os.path.relpath(p, _RUNNER)), p))
    return sorted(set(items))


def _secret_scan(items):
    """secret-free 不变式:bundle 里不得夹带凭证/本地敏感文件。命中即 abort(never ship secrets)。"""
    hits = [arc for arc, _ in items if _SECRET_RE.search(arc)]
    if hits:
        sys.exit(f"✗ bundle secret-scan 命中(拒绝打包):{hits[:5]}")


_APPLY_WRAP = """#!/usr/bin/env bash
# bundle 根 applier(ADR 0055):把解包后的声明当 TEAM_DIR,跑该手原生 applier → 落本机原生位。
# 与"有 repo 直接 apply"同一代码同一输入 → 逐字节一致。
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
export TEAM_DIR="$HERE/team"
export OC_CC_HOME="${OC_CC_HOME:-$HOME/.claude}"
export OC_CODEX_HOME="${OC_CODEX_HOME:-${CODEX_HOME:-$HOME/.codex}}"
export OC_HARNESS_VERSION="__VERSION__"   # 版本戳 = bundle 内容哈希(session-start 漂移检测据此)
export OC_RUNNER_SOURCE="$HERE/runner"     # 顶层 Runner 制品；Team materialize 只运输
bash "$HERE/team/materialize/compile/__HAND__/apply.sh"
"""


def build(hand, out_dir):
    items = _collect()
    _secret_scan(items)
    # 内容哈希(version):sorted(arcname + sha256(bytes)),tar 时间戳无关 → 制品变才变。
    # version = 内容哈希(文件 + hand);不含 wrap(wrap 内嵌 version → 否则循环依赖)。
    h = hashlib.sha256()
    for arc, p in items:
        with open(p, "rb") as f:
            b = f.read()
        h.update(arc.encode() + b"\0" + hashlib.sha256(b).hexdigest().encode() + b"\n")
    h.update(b"hand\0" + hand.encode())
    version = h.hexdigest()[:12]
    wrap = _APPLY_WRAP.replace("__HAND__", hand).replace("__VERSION__", version)

    os.makedirs(out_dir, exist_ok=True)
    tar_path = os.path.join(out_dir, f"{hand}.tar.gz")
    # 确定性 tar:固定 mtime=0、排序、去 uid/gid → 同内容同字节(便于缓存/幂等)。
    def _norm(ti):
        ti.mtime = 0; ti.uid = ti.gid = 0; ti.uname = ti.gname = ""
        return ti
    with tarfile.open(tar_path, "w:gz") as tar:
        for arc, p in items:
            tar.add(p, arcname=arc, filter=_norm)
        wb = wrap.encode()
        ti = tarfile.TarInfo("apply.sh"); ti.size = len(wb); ti.mode = 0o755
        _norm(ti); tar.addfile(ti, io.BytesIO(wb))

    manifest = {"schema": "oc.bundle/1", "hand": hand, "version": version,
                "files": len(items) + 1, "tar": os.path.basename(tar_path)}
    with open(os.path.join(out_dir, f"{hand}.manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"✓ bundle {hand}: {tar_path}  version={version}  files={len(items)+1}")
    return manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hand", choices=["cc", "codex"], default=None, help="默认全部")
    ap.add_argument("--out", default=os.path.join(_TEAM, ".gen", "bundles"))
    a = ap.parse_args()
    hands = [a.hand] if a.hand else ["cc", "codex"]
    for hd in hands:
        build(hd, a.out)


if __name__ == "__main__":
    main()
