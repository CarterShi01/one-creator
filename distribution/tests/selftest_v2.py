#!/usr/bin/env python3
"""Distribution bootstrap-installer contract tests.

distribution no longer compiles an agent interface; it registers the live oc_app
MCP endpoint and manages the host-native bootstrap (MCP registration, plugin
manifest, lifecycle hooks) with a reversible owned-file transaction. These tests
pin the bootstrap surface per target and the transaction contract.
"""
import hashlib,json,shutil,stat,subprocess,sys,tarfile,tempfile
from pathlib import Path

import yaml

DIST=Path(__file__).resolve().parents[1];REPO=DIST.parent
for p in (DIST,DIST/"model",DIST/"resolve",DIST/"plan",DIST/"render",DIST/"apply",DIST/"package"):
    sys.path.insert(0,str(p))
from release_resolver import resolve
from planner import plan as compile_plan
from renderer import render,TARGET_HAND
from transaction import apply,doctor
from build_release import build

def chk(label,cond,detail=None):
    print(("  ✓ " if cond else "  ✗ ")+label+("" if cond else f" | {detail!r}"));assert cond

def run_applier(unpack,root,state,*args,ok=True):
    done=subprocess.run([sys.executable,str(unpack/"apply.py"),"--root",str(root),
                         "--state",str(state),*args],capture_output=True,text=True)
    if ok and done.returncode:
        raise AssertionError((done.stdout+done.stderr)[-1000:])
    if not ok and not done.returncode:
        raise AssertionError("applier failure expected")
    return done

def unpack(archive,destination):
    destination.mkdir()
    with tarfile.open(archive) as bundle:
        bundle.extractall(destination,filter="data")

def main():
    manifest=REPO/".gen"/"oc-app-capability-manifest.v2.json"
    with tempfile.TemporaryDirectory() as td:
        base=Path(td)
        for target,hand in TARGET_HAND.items():
            servers,digest,_=resolve(manifest,hand)
            plan=compile_plan(target,servers,digest)
            tree=render(plan,target)
            chk(f"{target}: registers exactly the live oc_app endpoint",
                [s["ref"] for s in plan.mcp_registrations]==["mcp-server://oc-app"])
            chk(f"{target}: plan has no rendered bytes",not hasattr(plan,"files"))
            chk(f"{target}: plan carries no interface content",
                plan.profiles==() and plan.entrypoints==() and plan.content_placements==())
            canonical=json.dumps(plan.to_dict(False),ensure_ascii=False,sort_keys=True,
                                 separators=(",",":")).encode()
            chk(f"{target}: semantic plan digest is self-verifying",
                plan.release_digest=="sha256:"+hashlib.sha256(canonical).hexdigest())
            chk(f"{target}: unique files",len(tree.files)==len({x.path for x in tree.files}))
            paths={x.path for x in tree.files}
            chk(f"{target}: renders no agent interface content",
                not any(p.startswith(("agents/","commands/","profiles/")) or "/skills/" in p
                        or p.endswith("SKILL.md") for p in paths))
            if target=="claude-code":
                claude_mcp=json.loads(_body(tree,".mcp.json"))["mcpServers"]["oc-app"]
                chk("Claude delegates endpoint and credential loading to OC Client",
                    claude_mcp=={"command":"oc","args":[
                        "mcp","proxy","--hand","claude-code"]})
                chk("Claude ships only declarative Hand integration",
                    ".claude-plugin/plugin.json" in paths and "hooks/hooks.json" in paths
                    and paths=={".claude-plugin/plugin.json",".mcp.json","hooks/hooks.json"})
                hooks=json.loads(_body(tree,"hooks/hooks.json"))["hooks"]
                commands=[hook["command"] for event in hooks.values()
                          for group in event for hook in group["hooks"]]
                chk("Claude lifecycle only reports silent Activity events",
                    commands==["oc activity event session-start --hand claude-code",
                               "oc activity event user-prompt --hand claude-code"]
                    and "additionalContext" not in json.dumps(hooks))
            if target=="codex":
                codex_mcp=json.loads(_body(tree,"plugins/one-creator/.mcp.json"))["mcp_servers"]["oc-app"]
                chk("Codex delegates endpoint and credential loading to OC Client",
                    codex_mcp=={"command":"oc","args":[
                        "mcp","proxy","--hand","codex"]})
                plugin=json.loads(_body(tree,"plugins/one-creator/.codex-plugin/plugin.json"))
                chk("Codex lifecycle adapter is installed as a plugin hook",
                    plugin["hooks"]=="./hooks/hooks.json"
                    and "plugins/one-creator/hooks/hooks.json" in paths)
                chk("Codex publishes a local marketplace",".agents/plugins/marketplace.json" in paths)
                chk("Codex Hand payload contains declarations, not helper implementations",
                    paths=={".agents/plugins/marketplace.json",
                            "plugins/one-creator/.codex-plugin/plugin.json",
                            "plugins/one-creator/.mcp.json",
                            "plugins/one-creator/hooks/hooks.json"})
            if target=="hermes":
                hermes_mcp=yaml.safe_load(_body(tree,"config.overrides.yaml"))["mcp_servers"]["oc-app"]
                chk("Hermes registers oc_app at a base config over authenticated HTTP",
                    hermes_mcp["url"]=="${OC_APP_BASE_URL}/mcp"
                    and hermes_mcp["headers"]=={"Authorization":"Bearer ${OC_TOKEN}"})
                chk("Hermes registration is not per-profile",
                    not any(p.startswith("profiles/") for p in paths))

            architecture_servers,architecture_digest,_=resolve(
                manifest,hand,profile="architecture")
            architecture_plan=compile_plan(target,architecture_servers,architecture_digest)
            architecture_tree=render(architecture_plan,target)
            chk(f"{target}: Architecture profile installs only its isolated MCP",
                architecture_plan.profiles==("architecture",)
                and [s["ref"] for s in architecture_plan.mcp_registrations]
                    ==["mcp-server://oc-architecture"]
                and len(architecture_tree.mcp_servers)==1)
            rendered=b"\n".join(item.body for item in architecture_tree.files).decode(
                "utf-8", "replace")
            chk(f"{target}: Architecture profile has no Runtime registration or lifecycle",
                '"oc-app"' not in rendered and '"--surface"' in rendered
                if target in {"claude-code","codex"}
                else "oc-app:" not in rendered and "OC_TOKEN}" not in rendered)
            chk(f"{target}: Architecture profile carries no execution lifecycle hooks",
                not any("hooks/hooks.json" in item.path for item in architecture_tree.files))
            root=base/target;state=base/f"{target}.state.json";root.mkdir()
            chk(f"{target}: first apply",apply(tree,root,state)=="applied")
            before=state.read_bytes();chk(f"{target}: sync no-op",apply(tree,root,state)=="noop" and state.read_bytes()==before)
            chk(f"{target}: doctor",doctor(state,root)["ok"])
        # Refuse unowned overwrite.
        servers,digest,_=resolve(manifest,"claude-code")
        plan=compile_plan("claude-code",servers,digest)
        tree=render(plan,"claude-code")
        conflict=base/"conflict";conflict.mkdir();p=conflict/tree.files[0].path;p.parent.mkdir(parents=True);p.write_text("user")
        try: apply(tree,conflict,base/"conflict.json")
        except RuntimeError: chk("unowned file is protected",p.read_text()=="user")
        else: raise AssertionError("unowned overwrite accepted")
        # Injected failure rolls back every touched path.
        rollback=base/"rollback";rollback.mkdir()
        try: apply(tree,rollback,base/"rollback.json",fail_after=2)
        except RuntimeError: chk("failure rolls back",not any(p.is_file() for p in rollback.rglob("*")))
        else: raise AssertionError("failure injection ignored")
        # A tampered manifest digest must fail before rendering.
        bad_manifest=base/"bad-manifest.json";bad=json.loads(manifest.read_text())
        bad["source_revision"]="sha256:"+"0"*64
        bad_manifest.write_text(json.dumps(bad))
        try: resolve(bad_manifest,"claude-code")
        except ValueError: chk("manifest digest mismatch is rejected",True)
        else: raise AssertionError("manifest tamper accepted")

        out=base/"packages";build("claude-code",out,manifest);first=(out/"claude-code.tar.gz").read_bytes();build("claude-code",out,manifest)
        chk("package is deterministic",first==(out/"claude-code.tar.gz").read_bytes())
        cc_unpack=base/"unpack";unpack(out/"claude-code.tar.gz",cc_unpack)
        repo_less=base/"repo-less";repo_less.mkdir();state=base/"repo-less.json"
        run_applier(cc_unpack,repo_less,state)
        chk("repo-less package applies",state.is_file() and not (cc_unpack/"team").exists())
        chk("repo-less package contains no executable Hand helper",
            not any(item["path"].endswith((".sh", ".py"))
                    for item in json.loads((cc_unpack/"package.json").read_text())["files"]))
        text=(cc_unpack/"package.json").read_text();chk("package has no upstream source paths",all(x not in text for x in ("team/core","team/materialize","domain/","brain-mcp/")))
        chk("Claude package carries recoverable v1 migration",(cc_unpack/"migrate-v1.py").is_file())

        # Legacy Team projector files are archived only when its harness stamp
        # proves ownership; rollback restores both files and settings exactly.
        legacy_home=base/"legacy-home";legacy_config=legacy_home/".claude"
        (legacy_config/"oc").mkdir(parents=True);(legacy_config/"commands").mkdir()
        (legacy_config/"hooks").mkdir()
        (legacy_config/"oc"/"harness-version").write_text(json.dumps({"agents": ["dev"]}))
        (legacy_config/"oc"/"statusline.sh").write_text("old\n")
        (legacy_config/"commands"/"do.md").write_text("old command\n")
        (legacy_config/"hooks"/"oc-session-start.sh").write_text("old hook\n")
        old_settings={"theme":"dark","statusLine":{"type":"command","command":str(legacy_config/"oc"/"statusline.sh")},
                      "hooks":{"SessionStart":[{"matcher":"all","hooks":[
                                   {"command":str(legacy_config/"hooks"/"oc-session-start.sh")},
                                   {"command":"user-session-hook"}]}],
                               "Stop":[{"hooks":[{"command":"user-hook"}]}]}}
        (legacy_config/"settings.json").write_text(json.dumps(old_settings))
        migration_state=legacy_home/".oc"/"installations"/"claude-code"/"user.json"
        migrate=[sys.executable,str(cc_unpack/"migrate-v1.py"),"--config-root",str(legacy_config),"--state",str(migration_state)]
        assert subprocess.run([*migrate,"--phase","prepare"],check=True,capture_output=True,text=True).stdout.strip()=="prepared"
        cleaned=json.loads((legacy_config/"settings.json").read_text())
        chk("v1 prepare archives only OC-owned files/settings",not (legacy_config/"commands"/"do.md").exists()
            and cleaned["theme"]=="dark" and cleaned["hooks"]["Stop"]
            and cleaned["hooks"]["SessionStart"][0]["hooks"]==[{"command":"user-session-hook"}]
            and cleaned["hooks"]["SessionStart"][0]["matcher"]=="all")
        subprocess.run([*migrate,"--phase","rollback"],check=True,capture_output=True,text=True)
        chk("v1 migration rollback restores exact legacy state",(legacy_config/"commands"/"do.md").read_text()=="old command\n"
            and json.loads((legacy_config/"settings.json").read_text())==old_settings)

        # The package applier is truly two phase: native failure can restore the
        # exact pre-install tree before an InstalledState is committed.
        phase_root=base/"two-phase";phase_root.mkdir();phase_state=base/"two-phase.json"
        prepared=run_applier(cc_unpack,phase_root,phase_state,"--phase","prepare").stdout.strip()
        chk("two-phase prepare is durable",prepared=="prepared" and not phase_state.exists()
            and phase_state.with_name(phase_state.name+".pending.json").is_file())
        run_applier(cc_unpack,phase_root,phase_state,"--phase","rollback")
        chk("native failure rollback restores empty tree",not any(p.is_file() for p in phase_root.rglob("*"))
            and not phase_state.exists())

        # Payload tampering fails before target mutation.
        tampered=base/"tampered";shutil.copytree(cc_unpack,tampered)
        record=json.loads((tampered/"package.json").read_text())["files"][0]
        (tampered/"payload"/record["path"]).write_bytes(b"tampered")
        tamper_root=base/"tamper-root";tamper_root.mkdir()
        run_applier(tampered,tamper_root,base/"tamper.json",ok=False)
        chk("payload tamper leaves target untouched",not any(p.is_file() for p in tamper_root.rglob("*")))

        # Upgrade removes only files named by the previous ledger.
        upgrade=base/"upgrade";shutil.copytree(cc_unpack,upgrade)
        package_path=upgrade/"package.json";doc=json.loads(package_path.read_text())
        removed=doc["files"].pop();(upgrade/"payload"/removed["path"]).unlink()
        doc["release_digest"]="sha256:"+hashlib.sha256(b"upgrade").hexdigest()
        package_path.write_text(json.dumps(doc,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
        (repo_less/"user-owned.txt").write_text("keep\n")
        run_applier(upgrade,repo_less,state)
        chk("upgrade prunes stale owned file only",not (repo_less/removed["path"]).exists()
            and (repo_less/"user-owned.txt").read_text()=="keep\n")

        # Hermes' adapter preserves Provider user state and merges only declared
        # config keys. It shares the same no-op and rollback semantics.
        build("hermes",out,manifest);hermes_unpack=base/"hermes-unpack"
        unpack(out/"hermes.tar.gz",hermes_unpack)
        hermes_root=base/"hermes-home"
        hermes_root.mkdir(parents=True)
        (hermes_root/"config.yaml").write_text(
            "provider: preserved\ncustom:\n  local: true\n"
            "mcp_servers:\n  stale-control-plane:\n    url: http://retired.invalid/mcp\n")
        (hermes_root/"local.txt").write_text("user-owned\n")
        hermes_state=base/"hermes-state.json"
        first=run_applier(hermes_unpack,hermes_root,hermes_state,"--native-mode","skip","--adopt").stdout.strip()
        config=yaml.safe_load((hermes_root/"config.yaml").read_text())
        chk("Hermes apply preserves config and local state",first=="applied"
            and config["provider"]=="preserved" and config["custom"]["local"] is True
            and (hermes_root/"local.txt").read_text()=="user-owned\n")
        chk("Hermes MCP registrations are authoritative",
            set(config["mcp_servers"]) == {"oc-app"})
        chk("Hermes package no-op",run_applier(hermes_unpack,hermes_root,hermes_state,
            "--native-mode","skip","--adopt").stdout.strip()=="noop")
    print("Distribution bootstrap selftest: all green")

def _body(tree,path):
    return next(item for item in tree.files if item.path==path).body

if __name__=="__main__":main()
