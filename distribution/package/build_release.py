#!/usr/bin/env python3
"""Compile two releases into deterministic, repo-less target packages."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import sys
import tarfile
from pathlib import Path

DIST = Path(__file__).resolve().parents[1]
REPO = DIST.parent
for path in (DIST, DIST / "model", DIST / "resolve", DIST / "render"):
    if str(path) not in sys.path: sys.path.insert(0, str(path))

from release_resolver import resolve  # noqa:E402
from renderer import TARGET_HAND, render  # noqa:E402

APPLIER = r'''#!/usr/bin/env python3
import argparse,hashlib,json,os,shutil,tempfile
from datetime import datetime,timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent
def sha(b): return "sha256:"+hashlib.sha256(b).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",required=True);p.add_argument("--state",required=True);a=p.parse_args()
 root=Path(a.root).resolve();state=Path(a.state).resolve();m=json.loads((HERE/"package.json").read_text())
 old=json.loads(state.read_text()) if state.is_file() else {}; owned={x["path"] for x in old.get("owned_files",[])}
 if old.get("release_digest")==m["release_digest"] and all((root/x["path"]).is_file() and sha((root/x["path"]).read_bytes())==x["digest"] for x in old.get("owned_files",[])): print("noop");return
 conflicts=[x["path"] for x in m["files"] if (root/x["path"]).exists() and x["path"] not in owned]
 if conflicts: raise SystemExit("refuse to overwrite unowned files: "+repr(conflicts))
 stage=Path(tempfile.mkdtemp(prefix="oc-stage-",dir=str(state.parent))); backup=Path(tempfile.mkdtemp(prefix="oc-backup-",dir=str(state.parent))); changed=[]
 try:
  for x in m["files"]:
   d=stage/x["path"];d.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(HERE/"payload"/x["path"],d)
  for x in m["files"]:
   d=root/x["path"];b=backup/x["path"]
   if d.exists():b.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(d,b)
   d.parent.mkdir(parents=True,exist_ok=True);os.replace(stage/x["path"],d);changed.append(x["path"])
  for rel in owned-{x["path"] for x in m["files"]}:
   q=root/rel
   if q.is_file():q.unlink()
  out={"schema":"oc.installed-state/1","target":m["target"],"scope":"user","release_digest":m["release_digest"],"adapter_version":1,"profiles":m["profiles"],"owned_files":m["files"],"mcp_servers":m["mcp_servers"],"applied_at":datetime.now(timezone.utc).isoformat()}
  state.parent.mkdir(parents=True,exist_ok=True);tmp=state.with_suffix(".tmp");tmp.write_text(json.dumps(out,ensure_ascii=False,indent=2,sort_keys=True)+"\n");os.replace(tmp,state);print("applied")
 except Exception:
  for rel in reversed(changed):
   d=root/rel;b=backup/rel
   if b.exists():d.parent.mkdir(parents=True,exist_ok=True);os.replace(b,d)
   elif d.exists():d.unlink()
  raise
 finally:shutil.rmtree(stage,ignore_errors=True);shutil.rmtree(backup,ignore_errors=True)
main()
'''


def build(target: str, out: Path, profile_release: Path, mcp_manifest: Path):
    profiles, digest, _, _ = resolve(profile_release, mcp_manifest, TARGET_HAND[target])
    plan = render(target, profile_release, profiles, digest)
    files = {f"payload/{item.path}": item.body for item in plan.files}
    package = {"schema": "oc.distribution-package/2", "target": target,
               "release_digest": plan.release_digest, "profiles": list(plan.profiles),
               "files": [{"path": item.path, "digest": _sha(item.body), "owner": item.owner}
                         for item in plan.files],
               "mcp_servers": [s["ref"] for s in plan.mcp_servers],
               "degradations": list(plan.degradations)}
    files["package.json"] = (json.dumps(package, ensure_ascii=False, indent=2, sort_keys=True)+"\n").encode()
    files["apply.py"] = APPLIER.encode()
    out.mkdir(parents=True, exist_ok=True)
    tar_path = out / f"{target}.tar.gz"
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tar:
        for name, body in sorted(files.items()):
            info=tarfile.TarInfo(name);info.size=len(body);info.mtime=0;info.uid=info.gid=0
            info.uname=info.gname="";info.mode=0o755 if name=="apply.py" else 0o644
            tar.addfile(info,io.BytesIO(body))
    with tar_path.open("wb") as fp:
        with gzip.GzipFile(fileobj=fp, mode="wb", filename="", mtime=0) as gz: gz.write(raw.getvalue())
    manifest={"schema":"oc.bundle/2","target":target,"version":plan.release_digest,"files":len(files),
              "tar":tar_path.name,"tar_digest":_sha(tar_path.read_bytes())}
    (out/f"{target}.manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    return manifest


def _sha(body): return "sha256:"+hashlib.sha256(body).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument("--target",choices=sorted(TARGET_HAND));p.add_argument("--out",default=str(DIST/".gen"/"releases"));a=p.parse_args()
    targets=[a.target] if a.target else sorted(TARGET_HAND)
    for target in targets:
        result=build(target,Path(a.out),REPO/"agent-profile"/".gen"/"release",REPO/".gen"/"mcp-client-manifest.v1.json")
        print(f"✓ {target}: {result['version']} ({result['files']} files)")

if __name__=="__main__": main()
