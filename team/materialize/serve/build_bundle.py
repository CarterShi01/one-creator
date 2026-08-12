#!/usr/bin/env python3
"""Brain-side: package what one hand's apply needs into a self-contained bundle.

Bundle contract: self-contained (that hand's applier plus every declaration and
materialize source it reads), no repo paths, secret-free. A repo-less remote hand
pulls this bundle from the brain, unpacks it and runs apply.sh, producing output
byte-identical to applying with a real repo checkout — same applier code, same
input. `version` is a content hash decoupled from the repo's git SHA, so it
changes only when the artifact changes and `oc sync` is a natural no-op otherwise.

Usage: python3 serve/build_bundle.py [--hand cc|codex] [--out <dir>]
Produces <out>/<hand>.tar.gz plus <out>/<hand>.manifest.json.
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys
import tarfile

_HERE = os.path.dirname(os.path.abspath(__file__))          # team/materialize/serve
_MZ = os.path.dirname(_HERE)                                # team/materialize
_TEAM = os.path.dirname(_MZ)                                # team

# What the bundle includes: the declarations and materialize sources apply needs.
_TEAM_INCLUDE = ["core"]                                    # the declaration layer
_MZ_INCLUDE = ["__init__.py", "api.py",                     # the gate
               "model", "state",                            # model resolution plus runtime state
               "compile",                                   # the compile side
               os.path.join("client", "runner")]             # runner glue, pulled back in even though client/ as a whole is excluded
                                                              # without it, apply.sh's runner_bootstrap.deploy()
                                                              # would find no source file on the remote bundle path
                                                              # and silently skip deployment.
_MZ_EXCLUDE_DIRS = {"serve", "client", "tests", "install", "__pycache__"}
# Exact patterns for real credentials and local sensitive files, not any file
# whose name merely contains "secret"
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
    """→ [(arcname, abspath)], the bundle's file list, with arcname prefixed by team/
    so a repo-less unpack resolves correctly."""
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
    return sorted(set(items))


def _secret_scan(items):
    """The secret-free invariant: a bundle must carry no credential or local sensitive
    file. Any match aborts — secrets are never shipped."""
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
bash "$HERE/team/materialize/compile/__HAND__/apply.sh"
"""


def build(hand, out_dir):
    items = _collect()
    _secret_scan(items)
    # content hash for version: sorted(arcname + sha256(bytes)), independent of tar
    # timestamps, so it changes only when content changes. Excludes the wrapper
    # itself, which embeds version — otherwise a circular dependency.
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
    # deterministic tar: fixed mtime=0, sorted, no uid/gid, so identical content
    # produces identical bytes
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
