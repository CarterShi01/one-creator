#!/usr/bin/env python3
"""Distribution v2 resolver/package/transaction contract tests."""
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
    release=DIST/".gen"/"profiles";manifest=REPO/".gen"/"oc-app-capability-manifest.v2.json"
    with tempfile.TemporaryDirectory() as td:
        base=Path(td);entrypoint_golden=None;profile_golden={}
        for target,hand in TARGET_HAND.items():
            profiles,entrypoints,digest,_,_=resolve(release,manifest,hand)
            plan=compile_plan(target,profiles,entrypoints,digest)
            tree=render(plan,release,profiles,entrypoints)
            chk(f"{target}: profiles resolve",bool(profiles))
            chk(f"{target}: entrypoints resolve",len(entrypoints)==10)
            chk(f"{target}: plan has no rendered bytes",not hasattr(plan,"files"))
            canonical=json.dumps(plan.to_dict(False),ensure_ascii=False,sort_keys=True,
                                 separators=(",",":")).encode()
            chk(f"{target}: semantic plan digest is self-verifying",
                plan.release_digest=="sha256:"+hashlib.sha256(canonical).hexdigest())
            chk(f"{target}: unique files",len(tree.files)==len({x.path for x in tree.files}))
            chk(f"{target}: short advertisement",
                all(len(item["description"])<=180 for item in plan.disclosure["advertised"]))
            logical_entrypoints={item["ref"]:{
                "operations":item["operations"],"resources":item["resources"],
                "contents":item["contents"]}
                for item in plan.disclosure["views"] if item["kind"]=="entrypoint"}
            if entrypoint_golden is None: entrypoint_golden=logical_entrypoints
            chk(f"{target}: entrypoint logical views match cross-target golden",
                logical_entrypoints==entrypoint_golden)
            logical_profiles={item["ref"]:{
                "operations":item["operations"],"resources":item["resources"],
                "contents":item["contents"]}
                for item in plan.disclosure["views"] if item["kind"]=="profile"}
            shared={ref for ref in logical_profiles if ref in profile_golden}
            chk(f"{target}: shared Profile refs preserve target-neutral logical views",
                all(logical_profiles[ref]==profile_golden[ref] for ref in shared))
            profile_golden.update(logical_profiles)
            if target=="claude-code":
                modes={item["feature"]:item["mode"] for item in plan.conformance}
                chk("Claude adapter does not misreport schema defer as exact filtering",
                    modes["mcp_schema_defer"]=="native"
                    and modes["mcp_operation_filter"]=="unsupported")
                github_filter=next(item for item in plan.operation_filters
                    if item["view"]=="profile://business/dev"
                    and item["server"]=="mcp-server://team/github-mcp")
                chk("Business connector allow compiles to logical include filter",
                    github_filter["mode"]=="include"
                    and "connector://github-mcp/operation/create-pull-request"
                        in github_filter["operations"])
                mcp_file=next(item for item in tree.files if item.path==".mcp.json")
                claude_mcp=json.loads(mcp_file.body)["mcpServers"]["oc-app"]
                chk("Claude adapter binds OC App bearer auth to the hand token",
                    claude_mcp["headers"]=={"Authorization":"Bearer ${OC_TOKEN}"}
                    and claude_mcp["url"]=="${OC_APP_MCP_URL}/mcp")
            if target=="hermes":
                ambient=next(item for item in tree.files
                    if item.path=="profiles/ambient-officer/config.overrides.yaml")
                native_server=yaml.safe_load(ambient.body)["mcp_servers"]["oc-app"]
                native=native_server["tools"]["include"]
                chk("Hermes adapter emits the fixed Contexture gateway view",
                    native == ["contexture_invoke", "contexture_invoke_read_only"])
                chk("Hermes adapter binds OC App bearer auth to the hand token",
                    native_server["headers"]=={"Authorization":"Bearer ${OC_TOKEN}"}
                    and native_server["url"]=="${OC_APP_MCP_URL}/mcp")
                chk("Hermes adapter preserves entrypoint body-load behavior",
                    sum(item.path.startswith("oc/entrypoints/oc-command-")
                        and item.path.endswith("/SKILL.md") for item in tree.files)==10)
                override=yaml.safe_load(ambient.body)
                chk("Hermes profiles share the installed entrypoint library",
                    override["skills"]["external_dirs"]==["../../oc/entrypoints"])
            if target=="codex":
                mcp_file=next(item for item in tree.files
                    if item.path=="plugins/one-creator/.mcp.json")
                codex_mcp=json.loads(mcp_file.body)["mcp_servers"]
                chk("Codex adapter emits official bundled MCP shape",
                    "oc-app" in codex_mcp and "url" in codex_mcp["oc-app"]
                    and "type" not in codex_mcp["oc-app"])
                chk("Codex adapter binds OC App bearer auth to the hand token",
                    codex_mcp["oc-app"]["bearer_token_env_var"]=="OC_TOKEN"
                    and codex_mcp["oc-app"]["url"]=="${OC_APP_MCP_URL}/mcp")
                chk("Codex adapter starts from the fixed Contexture gateway view",
                    codex_mcp["oc-app"]["enabled_tools"]
                    == ["contexture_invoke", "contexture_invoke_read_only"])
                plugin_file=next(item for item in tree.files
                    if item.path=="plugins/one-creator/.codex-plugin/plugin.json")
                plugin=json.loads(plugin_file.body)
                chk("Codex lifecycle adapter is installed as a plugin hook",
                    plugin["hooks"]=="./hooks/hooks.json"
                    and any(item.path=="plugins/one-creator/hooks/session-start.sh"
                            for item in tree.files))
            root=base/target;state=base/f"{target}.state.json";root.mkdir()
            chk(f"{target}: first apply",apply(tree,root,state)=="applied")
            if target=="codex":
                project=base/"codex-project";(project/".oc").mkdir(parents=True)
                (project/".oc"/"project").write_text("progressive-disclosure\n")
                hook=root/"plugins/one-creator/hooks/session-start.sh"
                result=subprocess.run([str(hook)],cwd=project,capture_output=True,
                                      text=True,check=True)
                context=json.loads(result.stdout)["hookSpecificOutput"]
                chk("Codex lifecycle hook loads the shared project identity delta",
                    context["hookEventName"]=="SessionStart"
                    and "【项目】progressive-disclosure" in context["additionalContext"])
            before=state.read_bytes();chk(f"{target}: sync no-op",apply(tree,root,state)=="noop" and state.read_bytes()==before)
            chk(f"{target}: doctor",doctor(state,root)["ok"])
        # Refuse unowned overwrite.
        profiles,entrypoints,digest,_,_=resolve(release,manifest,"claude-code")
        plan=compile_plan("claude-code",profiles,entrypoints,digest)
        tree=render(plan,release,profiles,entrypoints)
        conflict=base/"conflict";conflict.mkdir();p=conflict/tree.files[0].path;p.parent.mkdir(parents=True);p.write_text("user")
        try: apply(tree,conflict,base/"conflict.json")
        except RuntimeError: chk("unowned file is protected",p.read_text()=="user")
        else: raise AssertionError("unowned overwrite accepted")
        # Injected failure rolls back every touched path.
        rollback=base/"rollback";rollback.mkdir()
        try: apply(tree,rollback,base/"rollback.json",fail_after=2)
        except RuntimeError: chk("failure rolls back",not any(p.is_file() for p in rollback.rglob("*")))
        else: raise AssertionError("failure injection ignored")
        # A mismatched OC App/Profile view must fail before rendering.
        bad_manifest=base/"bad-manifest.json";bad=json.loads(manifest.read_text())
        bad["source_revision"]="sha256:"+"0"*64
        bad_manifest.write_text(json.dumps(bad))
        try: resolve(release,bad_manifest,"claude-code")
        except ValueError: chk("cross-release mismatch is rejected",True)
        else: raise AssertionError("cross-release mismatch accepted")

        out=base/"packages";a=build("claude-code",out,release,manifest);first=(out/"claude-code.tar.gz").read_bytes();build("claude-code",out,release,manifest)
        chk("package is deterministic",first==(out/"claude-code.tar.gz").read_bytes())
        cc_unpack=base/"unpack";unpack(out/"claude-code.tar.gz",cc_unpack)
        repo_less=base/"repo-less";repo_less.mkdir();state=base/"repo-less.json"
        run_applier(cc_unpack,repo_less,state)
        chk("repo-less package applies",state.is_file() and not (cc_unpack/"team").exists())
        executable = next(item for item in json.loads((cc_unpack/"package.json").read_text())["files"]
                          if item["path"].endswith(".sh") and item["mode"] == 0o755)
        chk("package preserves executable payload modes",
            stat.S_IMODE((repo_less/executable["path"]).stat().st_mode) == 0o755)
        (repo_less/executable["path"]).chmod(0o644)
        chk("mode drift is repaired",run_applier(cc_unpack,repo_less,state).stdout.strip()=="applied"
            and stat.S_IMODE((repo_less/executable["path"]).stat().st_mode) == 0o755)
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
        build("hermes",out,release,manifest);hermes_unpack=base/"hermes-unpack"
        unpack(out/"hermes.tar.gz",hermes_unpack)
        hermes_root=base/"hermes-home";profile=hermes_root/"profiles"/"infra-manager"
        profile.mkdir(parents=True);(profile/"config.yaml").write_text(
            "provider: preserved\ncustom:\n  local: true\n"
            "mcp_servers:\n  stale-control-plane:\n    url: http://retired.invalid/mcp\n")
        (profile/"local.txt").write_text("user-owned\n")
        hermes_state=base/"hermes-state.json"
        first=run_applier(hermes_unpack,hermes_root,hermes_state,"--native-mode","skip","--adopt").stdout.strip()
        config=yaml.safe_load((profile/"config.yaml").read_text())
        chk("Hermes apply preserves config and local state",first=="applied"
            and config["provider"]=="preserved" and config["custom"]["local"] is True
            and (profile/"local.txt").read_text()=="user-owned\n")
        chk("Hermes MCP registrations are authoritative",
            set(config["mcp_servers"]) == {"oc-app"})
        chk("Hermes package no-op",run_applier(hermes_unpack,hermes_root,hermes_state,
            "--native-mode","skip","--adopt").stdout.strip()=="noop")
        before=(profile/"SOUL.md").read_bytes();failed_state=base/"hermes-failed.json"
        run_applier(hermes_unpack,hermes_root,failed_state,"--native-mode","skip",
                    "--adopt","--fail-after","3",ok=False)
        chk("Hermes failure rolls back exactly",(profile/"SOUL.md").read_bytes()==before
            and not failed_state.with_name(failed_state.name+".pending.json").exists())
    print("Distribution v2 selftest: all green")
if __name__=="__main__":main()
