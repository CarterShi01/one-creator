#!/usr/bin/env python3
"""Distribution v2 resolver/package/transaction contract tests."""
import hashlib,json,subprocess,sys,tarfile,tempfile
from pathlib import Path

DIST=Path(__file__).resolve().parents[1];REPO=DIST.parent
for p in (DIST,DIST/"model",DIST/"resolve",DIST/"render",DIST/"apply",DIST/"package"):
    sys.path.insert(0,str(p))
from release_resolver import resolve
from renderer import render,TARGET_HAND
from transaction import apply,doctor
from build_release import build

def chk(label,cond,detail=None):
    print(("  ✓ " if cond else "  ✗ ")+label+("" if cond else f" | {detail!r}"));assert cond

def main():
    release=REPO/"agent-profile"/".gen"/"release";manifest=REPO/".gen"/"mcp-client-manifest.v1.json"
    with tempfile.TemporaryDirectory() as td:
        base=Path(td)
        for target,hand in TARGET_HAND.items():
            profiles,digest,_,_=resolve(release,manifest,hand);plan=render(target,release,profiles,digest)
            chk(f"{target}: profiles resolve",bool(profiles));chk(f"{target}: unique files",len(plan.files)==len({x.path for x in plan.files}))
            root=base/target;state=base/f"{target}.state.json";root.mkdir()
            chk(f"{target}: first apply",apply(plan,root,state)=="applied")
            before=state.read_bytes();chk(f"{target}: sync no-op",apply(plan,root,state)=="noop" and state.read_bytes()==before)
            chk(f"{target}: doctor",doctor(state,root)["ok"])
        # Refuse unowned overwrite.
        profiles,digest,_,_=resolve(release,manifest,"claude-code");plan=render("claude-code",release,profiles,digest)
        conflict=base/"conflict";conflict.mkdir();p=conflict/plan.files[0].path;p.parent.mkdir(parents=True);p.write_text("user")
        try: apply(plan,conflict,base/"conflict.json")
        except RuntimeError: chk("unowned file is protected",p.read_text()=="user")
        else: raise AssertionError("unowned overwrite accepted")
        # Injected failure rolls back every touched path.
        rollback=base/"rollback";rollback.mkdir()
        try: apply(plan,rollback,base/"rollback.json",fail_after=2)
        except RuntimeError: chk("failure rolls back",not any(p.is_file() for p in rollback.rglob("*")))
        else: raise AssertionError("failure injection ignored")
        out=base/"packages";a=build("claude-code",out,release,manifest);first=(out/"claude-code.tar.gz").read_bytes();build("claude-code",out,release,manifest)
        chk("package is deterministic",first==(out/"claude-code.tar.gz").read_bytes())
        unpack=base/"unpack";unpack.mkdir();tarfile.open(out/"claude-code.tar.gz").extractall(unpack)
        repo_less=base/"repo-less";repo_less.mkdir();state=base/"repo-less.json"
        subprocess.run([sys.executable,str(unpack/"apply.py"),"--root",str(repo_less),"--state",str(state)],check=True,capture_output=True)
        chk("repo-less package applies",state.is_file() and not (unpack/"team").exists())
        text=(unpack/"package.json").read_text();chk("package has no upstream source paths",all(x not in text for x in ("team/core","team/materialize","domain/","brain-mcp/")))
    print("Distribution v2 selftest: all green")
if __name__=="__main__":main()
