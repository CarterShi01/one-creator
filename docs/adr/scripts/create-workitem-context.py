#!/usr/bin/env python3
"""Create the Storage Work Unit Context for one existing WorkItem.

The normal creation path calls the same deterministic repair logic through Brain's
`context_unit` port, with the target resolved by the Storage Catalog. This CLI is
for administrator repair and standalone testing only; production accepts no
repo/Hermes-Home fallback.

The unit is created when the WorkItem is created, not when context overflows:
`spec` / `plan` / `acceptance` hold the work's own basic definition — what to do,
how, and what counts as done — all of which is already known at creation time.
Only `reports/` is overflow-driven.

So this script lays down no empty templates. Anything derivable from the manifest
is generated into an `OC:GEN` block, and a person writes only the sections that
cannot be derived. Filling the file with placeholders would make
`context_state()` report "materialized" over empty content, trading a visible gap
for an invisible lie.

Generated-block contract:

    <!-- OC:GEN <id> … -->
    …body generated from the manifest…
    <!-- OC:END <id> -->

Inside a block is derived, with the WorkItem manifest as its source: change the
criteria through `workitem_update` and re-run. `--check` re-renders and compares,
so drift is red. Everything outside a block is human-written and never
overwritten.
"""

import argparse
import glob
import json
import os
import re
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)
WORKITEM_REF = re.compile(
    r"^workitem://(?P<project>[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?)/"
    r"(?P<id>wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?)$"
)
SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")
UNIT_DIR = re.compile(r"^(?P<id>wi_[a-z0-9][a-z0-9._-]*?)-(?P<slug>[a-z0-9][a-z0-9-]*)$")

# Generated blocks. The ids are a closed set: an unknown id in a template is an
# error, so a block nobody generates cannot become a silent hole.
BLOCK = re.compile(
    # The opening comment may span several lines. Pinning it to one line with
    #    `[^\n]*` makes a multi-line block silently fail to match and go
    #    unreplaced while the script still reports success — exactly the failure
    #    mode this file exists to remove. `.*?` stops at the first `-->`, and a
    #    comment cannot contain another one.
    r"(?P<open><!-- OC:GEN (?P<id>[a-z0-9-]+).*?-->\n)"
    r"(?P<body>.*?)"
    r"(?P<close><!-- OC:END (?P=id) -->)",
    re.S,
)
GEN_MARKER = re.compile(r"<!-- OC:GEN ([a-z0-9-]+)")
KNOWN_BLOCKS = frozenset(("verbatim", "success", "not-this", "premises", "criteria-table"))
DOCS = ("spec.md", "plan.md", "acceptance.md")
DEFAULT_USER = os.environ.get("OC_USER") or "founder"


class ContextError(Exception):
    pass


def _storage():
    if REPO not in sys.path:
        sys.path.append(REPO)
    import storage
    return storage if storage.configured() else None


def _principal():
    return os.environ.get("OC_MCP_PRINCIPAL") or os.environ.get("OC_USER") or "founder"


def _storage_work_root(storage):
    return os.path.abspath(os.fspath(storage.collection_path("work.unit")))


def _storage_manifest_root(storage):
    return os.path.abspath(os.fspath(storage.location(
        "recovery.workitem-export", principal=_principal(), purpose="recovery").path))


# ── Generation ──────────────────────────────────────────────────────────────

def _bullets(values, empty):
    values = [str(v).strip() for v in (values or []) if str(v).strip()]
    return "\n".join("- %s" % v for v in values) if values else empty


def generated_blocks(manifest):
    """manifest → {block_id: body}. A pure function that never touches disk, shared by
    generation and comparison, so the two cannot disagree."""
    manifest = manifest or {}
    ask = manifest.get("ask") or {}
    criteria = [str(v).strip() for v in (manifest.get("success_criteria") or []) if str(v).strip()]

    verbatim = str(ask.get("verbatim") or "").strip()
    if verbatim:
        # The original words come through verbatim, blockquote-indented only —
        # never reworded, summarized or "tidied".
        quoted = "\n".join("> %s" % line if line.strip() else ">"
                           for line in verbatim.splitlines())
        verbatim_block = "> **原话**(`ask.verbatim`,一字不改):\n>\n%s" % quoted
    else:
        verbatim_block = ("> **原话**:这件活没有原话锚(没走 `/ask`)。"
                          "补法:`workitem_update` 写 `ask.verbatim`。")

    premises = _bullets(
        ask.get("premises"),
        "- (未声明前提 —— 没走 `/ask`;补法:`workitem_update` 写 `ask.premises`)")
    constraints = _bullets(manifest.get("constraints"), "- (无)")

    return {
        "verbatim": verbatim_block,
        "success": "\n".join("- **SC-%03d**:%s" % (index + 1, text)
                             for index, text in enumerate(criteria)) or "- (未声明成功判据)",
        "not-this": _bullets(
            ask.get("not_this"),
            "- (未声明反例 —— 只有正例的验收标准有无数种满足法;"
            "补法:`workitem_update` 写 `ask.not_this`)"),
        "premises": ("**前提**(`ask.premises` —— 被当成理所当然的东西;"
                     "被现实推翻时 `/result` 记 broken 并上浮 `/next`):\n\n%s\n\n"
                     "**约束**(`constraints`):\n\n%s" % (premises, constraints)),
        "criteria-table": (
            "| 成功判据 | 判定 | 证据 refs |\n|---|---|---|\n"
            + ("\n".join("| %s | [pass/fail] | [`repo://` / `kanban://`] |" % text
                         for text in criteria)
               or "| (未声明成功判据) | — | — |")),
    }


def apply_blocks(text, blocks, *, source):
    """Fill generated bodies into the `OC:GEN` blocks. Nothing outside is touched."""
    paired = [match.group("id") for match in BLOCK.finditer(text)]
    unknown = set(paired) - KNOWN_BLOCKS
    if unknown:
        raise ContextError("%s 含未知生成块 %s(闭集:%s)"
                           % (source, sorted(unknown), sorted(KNOWN_BLOCKS)))
    # fail-loud: open markers not matching paired blocks means a block went
    #   unparsed — usually an unbalanced GEN/END, or a regex that cannot span its
    #   comment. Silently skipping and reporting success writes nothing at all.
    declared = GEN_MARKER.findall(text)
    if len(declared) != len(paired):
        raise ContextError(
            "%s 有 %d 个 OC:GEN 标记但只解析出 %d 个配对块 —— 未配对的:%s"
            % (source, len(declared), len(paired),
               sorted(set(declared) - set(paired)) or "(GEN/END 数量不匹配)"))

    def swap(match):
        body = blocks.get(match.group("id"))
        if body is None:
            return match.group(0)
        return "%s%s\n%s" % (match.group("open"), body.rstrip("\n"), match.group("close"))

    return BLOCK.sub(swap, text)


def _frontmatter(text, manifest, workitem_ref):
    """Change only the three derived fields; the rest of the frontmatter is
    human-written and left alone."""
    text = text.replace('workitem_ref: ""', "workitem_ref: %s" % workitem_ref, 1)
    if not manifest:
        return text
    title = str(manifest.get("title") or "").strip()
    objective = str(manifest.get("objective") or "").strip().splitlines()
    summary = objective[0][:200] if objective else ""
    # These two lines may carry a trailing comment in the template, so `$` must
    #    not be pinned right after the quote — that would silently fail to replace,
    #    which is the hardest kind of failure to notice.
    if title:
        text = re.sub(r'^title: ".*?"(?P<tail>\s*#.*)?$',
                      lambda m: 'title: "%s"%s' % (title.replace('"', "'"), m.group("tail") or ""),
                      text, count=1, flags=re.M)
    if summary:
        text = re.sub(r'^summary: ""(?P<tail>\s*#.*)?$',
                      lambda m: 'summary: "%s"%s' % (summary.replace('"', "'"),
                                                     m.group("tail") or ""),
                      text, count=1, flags=re.M)
    return text


def render(template_dir, name, workitem_ref, manifest=None):
    with open(os.path.join(template_dir, name), encoding="utf-8") as stream:
        content = stream.read()
    if 'workitem_ref: ""' not in content:
        raise ContextError("template %s has no WorkItem marker" % name)
    content = _frontmatter(content, manifest, workitem_ref)
    if manifest:
        content = apply_blocks(content, generated_blocks(manifest), source=name)
    return content


# ── Work Unit creation / repair ─────────────────────────────────────────────

def _templates():
    # The document plane owns the installed templates.  The WorkItem domain owns
    # their required-path contract; this materializer deliberately has no
    # dependency on the retired top-level project package.
    candidates = [
        os.environ.get("OC_WORKITEM_TEMPLATES"),
        os.path.join(HERE, "..", "templates", "single"),
        os.path.join(HERE, "..", "templates", "work"),
    ]
    for candidate in candidates:
        if candidate and os.path.isdir(candidate):
            return os.path.abspath(candidate)
    raise ContextError("WorkItem document templates are unavailable")


def _write_new(path, content):
    if os.path.exists(path):
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "x", encoding="utf-8") as stream:
        stream.write(content)
    return True


def _refresh_blocks(path, manifest):
    """An existing file: refresh the generated blocks only, leaving human-written parts
    untouched."""
    with open(path, encoding="utf-8") as stream:
        before = stream.read()
    after = apply_blocks(before, generated_blocks(manifest), source=path)
    if after == before:
        return False
    with open(path, "w", encoding="utf-8") as stream:
        stream.write(after)
    return True


def work_root(explicit=None):
    """The Storage Work Unit collection; an explicit root is only for isolated tests
    and administrator repair.

    Location is a constant now that Memory is centralized, so the old index,
    .gitignore and staleness machinery is gone: its only reason to exist was that
    one context might live on N machines and be out of date, and there is one copy.

    What remains on the hand side is a disposable cache, which this script does not
    manage: a cache is not truth, needs no index and no staleness detection, and
    can be deleted and re-fetched.
    """
    if explicit:
        return os.path.abspath(os.path.expanduser(explicit))
    storage = _storage()
    if storage is not None:
        storage.require_activation(storage.MEMORY_WORK_SCOPE)
        return _storage_work_root(storage)
    raise ContextError(
        "OC_STORAGE_ROOT is required; pass --root only for isolated tests or explicit repair")


def unit_path(root, project, unit_name):
    """`<center>/memory/<project>/<unit>` — there is no user segment in the path.

    Splitting directories by owner would hide two project members' conclusions from
    each other, halving the compounding. Ownership is recorded in each file's
    frontmatter `owner`, and visibility goes through `project.members`. See
    docs/design/20-modules/knowledge.md §1 and docs/design/60-data/storage.md §2.
    """
    storage = _storage()
    if storage is not None and os.path.abspath(root) == _storage_work_root(storage):
        return os.fspath(storage.location(
            "work.unit", project=project, unit=unit_name).path)
    return os.path.join(root, project, unit_name)


def create(root, workitem_ref, slug, manifest=None, user=DEFAULT_USER):
    """Materialize one Context unit at `<center>/memory/<project>/<wi_id>-<slug>/`.

    `user` is kept but only written into the frontmatter `owner`, never the path;
    see `unit_path`.
    """
    match = WORKITEM_REF.fullmatch(str(workitem_ref or ""))
    if not match:
        raise ValueError("workitem_ref must be workitem://<project>/<workitem-id>")
    if not SLUG.fullmatch(str(slug or "")):
        raise ValueError("slug must contain lowercase letters, digits, and hyphens")
    if not SLUG.fullmatch(str(user or "")):
        raise ValueError("user must contain lowercase letters, digits, and hyphens")
    root = os.path.abspath(root)
    os.makedirs(root, exist_ok=True)

    unit = unit_path(root, match.group("project"), "%s-%s" % (match.group("id"), slug))
    context_dir = os.path.join(unit, "context")
    os.makedirs(context_dir, exist_ok=True)
    os.makedirs(os.path.join(unit, "outputs"), exist_ok=True)
    # `reports/` is the only overflow-driven slot: it gets content when a run hits
    # one of the four boundaries. So create the directory and lay down no template.
    os.makedirs(os.path.join(unit, "reports"), exist_ok=True)

    template_dir = _templates()
    created, refreshed = [], []
    for name in DOCS:
        target = os.path.join(context_dir, name)
        if _write_new(target, render(template_dir, name, workitem_ref, manifest)):
            created.append(os.path.relpath(target, root).replace(os.sep, "/"))
        elif manifest and _refresh_blocks(target, manifest):
            refreshed.append(os.path.relpath(target, root).replace(os.sep, "/"))

    return {"path": unit, "created": created, "refreshed": refreshed,
            "generated": bool(manifest)}


# ── Generated-block drift ───────────────────────────────────────────────────
#
# This used to be three checks (index, staleness, drift); the first two are gone.
# Their only reason to exist was that one context might live on N machines and be
# out of date. With Memory centralized that failure mode is structurally
# impossible — removing them is not relaxing a check, the checked state no longer
# exists.
#
# What remains is drift: an `OC:GEN` block must equal a fresh render from the
# manifest. It is location-independent and still load-bears — it is the check that
# a person's own words were not rewritten by the system.
#
# The old staleness check also read the write-time export as its correctness
# baseline, which misjudges silently inside an export's dirty window. Nothing
# reads it for correctness any more.

def manifest_root(explicit=None):
    """Where WorkItem manifests come from.

    When `explicit` is given it is the only source. Falling back to the default
    after being handed a path that does not exist is a silent wrong answer: you
    believe you are checking A while checking B. A missing path returns None, which
    is visible.
    """
    if explicit:
        return os.path.abspath(explicit) if os.path.isdir(explicit) else None
    storage = _storage()
    if storage is not None:
        storage.require_activation(storage.OC_CORE_SCOPE)
        return _storage_manifest_root(storage)
    return None


def load_manifest(root, workitem_id):
    if not root:
        return None
    import yaml
    storage = _storage()
    storage_shape = (storage is not None and
                     os.path.abspath(root) == _storage_manifest_root(storage))
    pattern = (os.path.join(root, "*", workitem_id + ".yaml") if storage_shape
               else os.path.join(root, "*", "workitems", workitem_id + ".yaml"))
    for path in glob.glob(pattern):
        with open(path, encoding="utf-8") as stream:
            return yaml.safe_load(stream) or {}
    return None


def iter_units(root):
    """Walk `<center>/memory/<project>/<wi_id>-<slug>/`.

    Two levels, not three: there is no `<user>/` segment. Owner goes in the
    frontmatter, not the path; see `unit_path`.
    """
    storage = _storage()
    storage_shape = storage is not None and os.path.abspath(root) == _storage_work_root(storage)
    pattern = (os.path.join(root, "*", "work", "wi_*") if storage_shape
               else os.path.join(root, "*", "wi_*"))
    for path in sorted(glob.glob(pattern)):
        if not os.path.isdir(path):
            continue
        physical_rel = os.path.relpath(path, root).replace(os.sep, "/")
        pieces = physical_rel.split("/")
        project, name = pieces[0], pieces[-1]
        rel = "%s/%s" % (project, name)
        parsed = UNIT_DIR.fullmatch(name)
        yield {"path": path, "rel": rel, "project": project,
               "name": name, "id": parsed.group("id") if parsed else None,
               "slug": parsed.group("slug") if parsed else None,
               "ref": "work://%s/%s" % (project, name)}


def _unit_docs(unit):
    out = []
    for path in sorted(glob.glob(os.path.join(unit["path"], "**", "*.md"), recursive=True)):
        out.append(os.path.relpath(path, unit["path"]).replace(os.sep, "/"))
    return out


def check(root, manifests=None):
    """One check: generated blocks must not drift — an `OC:GEN` block equals a fresh
    render from the manifest.

    When the manifest is unreachable it degrades to a shape check and says so, via
    the `shape_only` count. Not reading a manifest in CI is normal; passing
    silently would not be.
    """
    root = os.path.abspath(root)
    manifest_dir = manifest_root(manifests)
    problems, checked, degraded, stale = [], 0, 0, []
    if not os.path.isdir(root):
        return {"problems": [], "content_checked": 0, "shape_only": 0, "stale": [],
                "manifest_root": manifest_dir, "missing_root": True}

    for unit in iter_units(root):
        if unit["id"] is None:
            problems.append("%s: 目录名不是 <workitem-id>-<slug>" % unit["rel"])
            continue
        manifest = load_manifest(manifest_dir, unit["id"])
        for doc in DOCS:
            path = os.path.join(unit["path"], "context", doc)
            if not os.path.isfile(path):
                problems.append("%s/context/%s: 缺失" % (unit["rel"], doc))
                continue
            with open(path, encoding="utf-8") as stream:
                text = stream.read()
            paired = [m.group("id") for m in BLOCK.finditer(text)]
            for stray in sorted(set(GEN_MARKER.findall(text)) - set(paired)):
                problems.append("%s/context/%s: 生成块 '%s' 没有配对的 GEN/END"
                                % (unit["rel"], doc, stray))
            for unknown in sorted(set(paired) - KNOWN_BLOCKS):
                problems.append("%s/context/%s: 未知生成块 '%s'" % (unit["rel"], doc, unknown))
            if manifest is None:
                degraded += 1
                continue
            checked += 1
            try:
                if apply_blocks(text, generated_blocks(manifest), source=path) != text:
                    problems.append(
                        "%s/context/%s: 生成块与 WorkItem manifest 漂移 —— 生成块是派生的,"
                        "改判据走 workitem_update 后重跑 scaffolder" % (unit["rel"], doc))
            except ContextError as error:
                problems.append(str(error))
        # check 3: staleness
        context = (manifest or {}).get("context") or {}
        pinned, current = context.get("shared_revision"), (manifest or {}).get("revision")
        if pinned and current and current > pinned:
            stale.append("%s: 总线上那份钉在第 %s 版,WorkItem 已到第 %s 版 —— 上下文过期"
                         % (unit["ref"], pinned, current))

    return {"problems": problems, "content_checked": checked, "shape_only": degraded,
            "stale": stale, "manifest_root": manifest_dir, "missing_root": False}


def backfill(root, manifests=None, statuses=("active",)):
    """Backfill materialization for existing WorkItems. An explicit action, on no
    automatic path."""
    import yaml
    from oc_app.modules.workitem.domain import work_unit_ref
    manifest_dir = manifest_root(manifests)
    if not manifest_dir:
        raise ContextError("找不到 WorkItem manifest 目录(给 --manifests 或配置存储根)")
    done = []
    storage = _storage()
    storage_shape = (storage is not None and
                     os.path.abspath(manifest_dir) == _storage_manifest_root(storage))
    pattern = (os.path.join(manifest_dir, "*", "wi_*.yaml") if storage_shape
               else os.path.join(manifest_dir, "*", "workitems", "wi_*.yaml"))
    for path in sorted(glob.glob(pattern)):
        with open(path, encoding="utf-8") as stream:
            manifest = yaml.safe_load(stream) or {}
        if manifest.get("status") not in statuses:
            continue
        try:
            unit_ref = work_unit_ref(manifest.get("context"))
        except (TypeError, ValueError):
            continue
        parsed = UNIT_DIR.fullmatch(os.path.basename(unit_ref.rstrip("/")))
        if not parsed:
            continue
        project = str(manifest.get("project_ref") or "").replace("project://", "", 1)
        owner = str(manifest.get("created_by_ref") or "").split("://")[-1] or DEFAULT_USER
        # owner goes in the frontmatter only, never the path (memory-plane.md §3)
        done.append(create(root, "workitem://%s/%s" % (project, manifest["id"]),
                           parsed.group("slug"), manifest,
                           user=owner if SLUG.fullmatch(owner) else DEFAULT_USER))
    return done


def _read_json(source):
    if source == "-":
        return json.load(sys.stdin)
    with open(source, encoding="utf-8") as stream:
        return json.load(stream)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("workitem_ref", nargs="?")
    parser.add_argument("slug", nargs="?")
    parser.add_argument("--root", help="Work Unit collection 根(仅隔离测试/显式修复；默认由 Storage 解析)")
    parser.add_argument("--user", default=DEFAULT_USER,
                        help="frontmatter 的 owner(默认 $OC_USER)。**不进路径** —— 见 unit_path")
    parser.add_argument("--from-json", dest="from_json", metavar="PATH|-",
                        help="WorkItem manifest JSON(`workitem_get` 的返回体或其 .workitem);"
                             "不给则只铺模板、不生成正文")
    parser.add_argument("--check", action="store_true",
                        help="生成块不漂(OC:GEN 块 == 从 manifest 重新渲染)")
    parser.add_argument("--backfill", action="store_true", help="给存量 active WorkItem 补物化")
    parser.add_argument("--manifests", help="WorkItem recovery manifest 根(仅 shape/check；默认由 Storage 解析)")
    args = parser.parse_args(argv)

    try:
        root = work_root(args.root)
        if args.check:
            result = check(root, args.manifests)
            if result.get("missing_root"):
                print("PASS 本机还没有 work 根(%s)—— 尚未物化过任何单元" % root)
                return 0
            for problem in result["problems"]:
                print("ERROR %s" % problem)
            if result["shape_only"]:
                print("NOTE %d 份文档只做了形检 —— 够不到 WorkItem manifest%s"
                      % (result["shape_only"],
                         "(隔离测试未注入 manifest，属显式 shape-only)"
                         if not result["manifest_root"] else ""))
            if result["problems"]:
                return 1
            print("PASS Context 单元(内容比对 %d 份 / 形检 %d 份)"
                  % (result["content_checked"], result["shape_only"]))
            return 0

        if args.backfill:
            units = backfill(root, args.manifests)
            print("backfilled %d units" % len(units))
            for unit in units:
                print("  %s (+%d new, %d refreshed)"
                      % (unit["path"], len(unit["created"]), len(unit["refreshed"])))
            return 0

        if not args.workitem_ref or not args.slug:
            parser.error("workitem_ref 与 slug 必填(除非用 --check / --backfill)")
        manifest = _read_json(args.from_json) if args.from_json else None
        if isinstance(manifest, dict) and "workitem" in manifest:
            manifest = manifest["workitem"]        # accept `workitem_get`'s whole response body
        result = create(root, args.workitem_ref, args.slug, manifest, user=args.user)
    except (OSError, ContextError, ValueError) as error:
        print("ERROR: %s" % error, file=sys.stderr)
        return 1
    print("WorkItem Context: %s" % result["path"])
    print("created: %d | refreshed: %d | generated-from-manifest: %s"
          % (len(result["created"]), len(result["refreshed"]),
             "yes" if result["generated"] else "no(只铺了模板 —— 给 --from-json 才生成正文)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
