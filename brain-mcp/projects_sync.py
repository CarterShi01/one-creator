#!/usr/bin/env python3
"""brain-mcp · projects_sync — 注册表 → webui workspace 句柄(方案 A 的"建壳脚本")。

把【中心化注册表 hermes-home/projects/】物化成 webui 能选的 workspace 句柄:
  · 本地项目(remote=false):句柄 = local_workdir = 真 clone。存在→登记;缺失→响亮 warn(不自动 clone)。
  · 远程项目(remote=true):句柄 = local_workdir = 【薄壳】。建空目录 + 写 .oc/project.yaml 指针(slug),
    让它在 webui workspace 下拉里可选、可作为 chat 的项目 scope;真执行在远端(board 那条线)。
然后把所有句柄写进【全局 workspaces.json】(各 profile 由 project-workspace-shared.sh 软链共享)。

为什么要壳:webui chat 的项目上下文来自选中 workspace;远程项目本机没 repo,给个壳(指向中心记录)
→ 远程项目也能在 chat 里被选中、scope 到它的 board + projects/<slug>/memory.md。壳是 handle,不是 repo。

容器内跑(/workspace 等是容器路径)。路径可配:HERMES_HOME / HERMES_WEBUI_STATE_DIR / OC_WORKSPACE_ROOT。
  python3 brain-mcp/projects_sync.py [--seed-from-workspaces] [--dry-run]

依赖:projects_registry(同目录,stdlib-only)。无 pyyaml 依赖。
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import projects_registry as reg  # noqa: E402


def _hermes_home():
    return os.path.abspath(os.path.expanduser(
        os.environ.get("HERMES_HOME") or "~/workspace/one-creator/hermes-home"))


def _global_workspaces_file():
    """与原生 config.py STATE_DIR 一致:HERMES_WEBUI_STATE_DIR 覆盖,否则 <home>/webui。"""
    sd = os.environ.get("HERMES_WEBUI_STATE_DIR") or os.path.join(_hermes_home(), "webui")
    return os.path.join(os.path.abspath(os.path.expanduser(sd)), "workspaces.json")


def _workspace_root():
    return os.path.abspath(os.path.expanduser(os.environ.get("OC_WORKSPACE_ROOT") or "/workspace"))


def _load_json(p, default):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f) or default
    except (OSError, ValueError):
        return default


# ── seed:从现有 workspaces.json 引导注册表(一次性迁移)──────────────────────

def seed_from_workspaces(dry=False):
    """把现有全局 workspaces.json 里的本地目录,登记成注册表里的本地项目(remote=false)。
    'Home'(/workspace 根)这类非项目入口跳过。幂等:已存在的 slug 不覆盖。"""
    from project import normalize  # 复用同一归一化(slug == board name)
    gw = _global_workspaces_file()
    entries = _load_json(gw, [])
    ws_root = _workspace_root()
    seeded = []
    for w in entries:
        path = (w.get("path") or "").rstrip("/")
        if not path:
            continue
        # 跳过 workspace 根本身(Home),它不是单个项目
        if os.path.abspath(path) == ws_root:
            continue
        # slug 一律由目录 basename 归一(= board name);workspaces.json 的 name 只是显示标签
        slug = normalize(os.path.basename(path))
        if not slug or reg.read(slug):
            continue  # 无效 / 已有(不覆盖)
        rec = {"slug": slug, "board": slug, "local_workdir": os.path.abspath(path),
               "remote": False}
        if dry:
            seeded.append((slug, "would-seed", os.path.abspath(path)))
        else:
            reg.write(slug, rec)
            seeded.append((slug, "seeded", os.path.abspath(path)))
    return seeded


# ── sync:注册表 → 句柄(建壳)+ 全局 workspaces.json ─────────────────────────

def _ensure_stub(handle, slug, dry=False):
    """远程项目的薄壳:建目录 + .oc/project slug 锚(统一锚,ADR 0039)。返回 (action)。"""
    if dry:
        return "would-stub" if not os.path.isdir(handle) else "stub-exists"
    os.makedirs(os.path.join(handle, ".oc"), exist_ok=True)
    # 统一 slug 锚 = .oc/project(一行 slug,project.py:_marker_slug 读这个);免 git、本地/远程同款。
    ptr = os.path.join(handle, ".oc", "project")
    if not os.path.isfile(ptr):
        with open(ptr, "w", encoding="utf-8") as f:
            f.write(f"# OC remote-project stub → 中心记录 hermes-home/projects/{slug}/\n{slug}\n")
    # 一个可见的占位说明,免得有人以为是空 repo
    rm = os.path.join(handle, "REMOTE-PROJECT.md")
    if not os.path.isfile(rm):
        with open(rm, "w", encoding="utf-8") as f:
            f.write(f"# {slug}(远程项目壳)\n\n"
                    f"这是远程项目 **{slug}** 的本地壳(handle),不是工作副本。\n"
                    f"真执行在远端;脑侧记录在 `hermes-home/projects/{slug}/`,看板在 board `{slug}`。\n")
    return "stub-ready"


def sync(dry=False):
    ws_root = _workspace_root()
    gw = _global_workspaces_file()
    report = {"local_ok": [], "local_missing": [], "remote_stub": [], "handles": []}

    for rec in reg.list_all():
        slug = rec.get("slug")
        if not slug:
            continue
        is_remote = bool(rec.get("remote"))
        handle = rec.get("local_workdir") or os.path.join(ws_root, slug)
        handle = os.path.abspath(os.path.expanduser(handle))
        # 把推导出的 handle 回写注册表(若原来没填)
        if not rec.get("local_workdir") and not dry:
            reg.ensure(slug, local_workdir=handle)

        if is_remote:
            action = _ensure_stub(handle, slug, dry=dry)
            report["remote_stub"].append((slug, action, handle))
        else:
            if os.path.isdir(handle):
                report["local_ok"].append((slug, handle))
            else:
                report["local_missing"].append((slug, handle))
                continue  # 本地缺真 clone:不建壳、不登记(响亮但不阻塞)
        report["handles"].append({"path": handle, "name": slug})

    # 合并进全局 workspaces.json:保留非项目入口(如 Home),项目句柄以注册表为准(按 path 去重)
    existing = _load_json(gw, [])
    handle_paths = {h["path"] for h in report["handles"]}
    merged = [w for w in existing
              if (w.get("path") or "").rstrip("/") not in
              {p.rstrip("/") for p in handle_paths}]
    # 把 Home/workspace 根保留在最前(若原来有)
    merged_paths = {(w.get("path") or "").rstrip("/") for w in merged}
    for h in report["handles"]:
        if h["path"].rstrip("/") not in merged_paths:
            merged.append(h)
    if not dry:
        os.makedirs(os.path.dirname(gw), exist_ok=True)
        with open(gw, "w", encoding="utf-8") as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)
    report["workspaces_file"] = gw
    report["workspaces_count"] = len(merged)
    return report


def main():
    ap = argparse.ArgumentParser(description="注册表 → webui workspace 句柄(建壳)")
    ap.add_argument("--seed-from-workspaces", action="store_true",
                    help="一次性:从现有 workspaces.json 引导本地项目进注册表")
    ap.add_argument("--dry-run", action="store_true", help="只打印,不落盘")
    args = ap.parse_args()

    print(f"  projects 根: {reg.root()}")
    print(f"  全局 workspaces.json: {_global_workspaces_file()}")
    if args.seed_from_workspaces:
        s = seed_from_workspaces(dry=args.dry_run)
        print(f"  seed:{len(s)} 个本地项目入注册表" + ("(dry)" if args.dry_run else ""))
        for slug, act, path in s:
            print(f"     · {slug:18} {act:11} {path}")

    r = sync(dry=args.dry_run)
    print(f"  本地 OK:{len(r['local_ok'])}  本地缺 clone(warn):{len(r['local_missing'])}  "
          f"远程壳:{len(r['remote_stub'])}")
    for slug, path in r["local_missing"]:
        print(f"     ⚠ 本地缺工作副本:{slug} → {path}(不登记,请 clone 或改 remote:true)")
    for slug, act, path in r["remote_stub"]:
        print(f"     · 远程壳 {slug:18} {act:11} {path}")
    print(f"  → 写 {r['workspaces_count']} 条进 {r['workspaces_file']}"
          + ("(dry)" if args.dry_run else ""))
    print("  下一步:team/scripts/project-workspace-shared.sh 把全局清单软链给各 profile。")


if __name__ == "__main__":
    main()
