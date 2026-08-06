#!/usr/bin/env python3
"""Create the git-backed Context directory for one existing WorkItem.

## 谁跑它,为什么不是大脑

`docker-compose.yml` 把工作区以 **`/workspace:ro`** 挂进 brain-mcp —— **大脑对项目 repo 只读**,
物化只能发生在有写权的一侧。此前 `context-lifecycle-spec-and-plan.md` §7 ① 由此得出
「接上真调用方 —— 结构上做不到」,**那个结论的范围推过头了**:它只证明了 brain-mcp 不能在
Python 里调本脚本,没有证明**手**不能调。而 `/do` 就跑在手上,手有 Bash、对 repo 有写权。
现在 `/do` 落卡后直接调本脚本,这一步不再靠人记得。

## 为什么建 WorkItem 时就该建(不是等溢出)

`spec` / `plan` / `acceptance` 装的是**这件活自身的基本定义** —— 要做什么、怎么做、什么算做完。
这三样在建 WorkItem 的那一刻**已经是已知信息**(`/do` 手上已有 title/objective/success_criteria/
constraints/ask/DAG 草案)。真正由溢出驱动的只有 `reports/`(跑起来撞到边界才有)。

★ 所以本脚本**不铺空模板**:能从 manifest 推出来的段落一律**生成**(`OC:GEN` 块),
  人只写推不出来的那几节。铺一堆 `[占位符]` 会让 `context_state()` 报「已物化」而内容是空的 ——
  把一个**可见的缺口**换成一个**不可见的谎**,比不建更糟。

## 生成块契约

    <!-- OC:GEN <id> … -->
    …由 manifest 生成的正文…
    <!-- OC:END <id> -->

块**内**是派生的,真相源是 WorkItem manifest:要改判据/反例/前提 → `workitem_update`,
再重跑本脚本。`--check` 会重新渲染并比对,漂了即红(验证面第①档:生成 + 构建期比对)。
块**外**的一切是人写的,本脚本永不覆盖。
"""

import argparse
import glob
import json
import os
import re
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
WORKITEM_REF = re.compile(
    r"^workitem://(?P<project>[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?)/"
    r"(?P<id>wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?)$"
)
SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")
UNIT_DIR = re.compile(r"^(?P<id>wi_[a-z0-9][a-z0-9._-]*?)-(?P<slug>[a-z0-9][a-z0-9-]*)$")

# 生成块。id 是**闭集** —— 模板里出现未知 id 即报错,防止「写了个块但没人生成它」这种静默空洞。
BLOCK = re.compile(
    # ⚠️ 开注释**可以跨多行**(说明写长了很自然)。这里曾经用 `[^\n]*` 钉在一行内,
    #    后果是多行注释的块**静默匹配不上、不被替换,而脚本照样报成功** ——
    #    正是本文件要消灭的那类失败。`.*?` 非贪婪到第一个 `-->` 即止,注释内不可能再有 `-->`。
    r"(?P<open><!-- OC:GEN (?P<id>[a-z0-9-]+).*?-->\n)"
    r"(?P<body>.*?)"
    r"(?P<close><!-- OC:END (?P=id) -->)",
    re.S,
)
GEN_MARKER = re.compile(r"<!-- OC:GEN ([a-z0-9-]+)")
KNOWN_BLOCKS = frozenset(("verbatim", "success", "not-this", "premises", "criteria-table"))
DOCS = ("spec.md", "plan.md", "acceptance.md")
DEFAULT_USER = os.environ.get("OC_USER") or "founder"
INDEX_NAME = "index.yaml"


class ContextError(Exception):
    pass


# ── 生成 ──────────────────────────────────────────────────────────────────────

def _bullets(values, empty):
    values = [str(v).strip() for v in (values or []) if str(v).strip()]
    return "\n".join("- %s" % v for v in values) if values else empty


def generated_blocks(manifest):
    """manifest → {block_id: 正文}。**纯函数**,不碰磁盘 —— 生成与比对共用它,故不可能对不上。"""
    manifest = manifest or {}
    ask = manifest.get("ask") or {}
    criteria = [str(v).strip() for v in (manifest.get("success_criteria") or []) if str(v).strip()]

    verbatim = str(ask.get("verbatim") or "").strip()
    if verbatim:
        # 原话逐字进来,只做 blockquote 缩进 —— 一个字都不许改写、总结、"顺一下"。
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
    """把生成正文填进 `OC:GEN` 块。块外一律不动。"""
    paired = [match.group("id") for match in BLOCK.finditer(text)]
    unknown = set(paired) - KNOWN_BLOCKS
    if unknown:
        raise ContextError("%s 含未知生成块 %s(闭集:%s)"
                           % (source, sorted(unknown), sorted(KNOWN_BLOCKS)))
    # ★ fail-loud:开标记数 ≠ 配对块数 = 有块没被解析(多半是 GEN/END 不配对,或正则跨不过
    #   它的注释)。此前这种情况是**静默跳过 + 报成功**,一个字都不会写进去。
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
    """只改三个派生字段;其余 frontmatter 是人写的,不动。"""
    text = text.replace('workitem_ref: ""', "workitem_ref: %s" % workitem_ref, 1)
    if not manifest:
        return text
    title = str(manifest.get("title") or "").strip()
    objective = str(manifest.get("objective") or "").strip().splitlines()
    summary = objective[0][:200] if objective else ""
    # ⚠️ 这两行在模板里**可能带尾注释**(`summary: ""   # 一句话,供 gen-work-index`),
    #    所以不能把 `$` 钉在引号后面 —— 那会静默不替换,而静默不替换正是最难发现的一类失败。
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


# ── 物化 ──────────────────────────────────────────────────────────────────────

def _templates():
    # 源布局与安装布局是两个名字,刻意的:
    #   源侧 materialize/templates/single/  = tier 1 单期档(ADR 0086 三档模型)
    #   项目侧 <ADR>/templates/work/        = runtime,不改名(ADR 0049 D1)
    candidates = [
        os.environ.get("OC_CONTEXT_TEMPLATES"),
        os.path.join(HERE, "..", "materialize", "templates", "single"),
        os.path.join(HERE, "..", "templates", "work"),
    ]
    for candidate in candidates:
        if candidate and os.path.isdir(candidate):
            return os.path.abspath(candidate)
    raise ContextError("WorkItem Context templates are unavailable")


def _write_new(path, content):
    if os.path.exists(path):
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "x", encoding="utf-8") as stream:
        stream.write(content)
    return True


def _refresh_blocks(path, manifest):
    """已存在的文件:只重刷生成块,人写的部分一个字不动。"""
    with open(path, encoding="utf-8") as stream:
        before = stream.read()
    after = apply_blocks(before, generated_blocks(manifest), source=path)
    if after == before:
        return False
    with open(path, "w", encoding="utf-8") as stream:
        stream.write(after)
    return True


def work_root(explicit=None):
    """手侧 Context 之家(ADR 0096)。`OC_WORK_ROOT` 覆盖,默认 `~/.oc/work`。

    这个根**同时就是 `oc-work-bus` 的 clone** —— 不跨机的单元由**生成的** `.gitignore`
    挡住不进 git,跨机的才被跟踪。同一份文件,推不推由声明算出来的规则决定,
    **零拷贝**(拷一份到"待推目录"就是抄第二遍,必漂)。
    """
    for candidate in (explicit, os.environ.get("OC_WORK_ROOT")):
        if candidate:
            return os.path.abspath(os.path.expanduser(candidate))
    return os.path.join(os.path.expanduser("~"), ".oc", "work")


def unit_path(root, user, project, unit_name):
    return os.path.join(root, user, project, unit_name)


def create(root, workitem_ref, slug, manifest=None, user=DEFAULT_USER):
    """物化一个手侧 Context 单元:`<root>/<user>/<project>/<wi_id>-<slug>/`。

    地址按 **owner → project → workitem**;产地(哪只手/哪台机)记在 manifest 的
    `context.origin_hand_ref` / `locations` 里,**不进路径** —— 手换机器时路径不该失效。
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

    unit = unit_path(root, user, match.group("project"),
                     "%s-%s" % (match.group("id"), slug))
    context_dir = os.path.join(unit, "context")
    os.makedirs(context_dir, exist_ok=True)
    os.makedirs(os.path.join(unit, "outputs"), exist_ok=True)
    # `reports/` 是唯一由**溢出**驱动的那一格(跑起来撞到 context-plane §2.2 四条边界才有内容),
    # 故只建空目录、不铺任何模板。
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


# ── 索引 · 陈旧 · 漂移 ────────────────────────────────────────────────────────
#
# 跨机最危险的失败不是「找不到」,是**「找到了但是旧的」**:手 B 拉到手 A 在 manifest 第 5 版
# 时推的 spec,而 manifest 已经到第 9 版(判据改过了);B 照着旧判据干完一整轮,
# **没有任何东西会报错**。索引存在的全部理由就是让这件事响起来。
#
# 索引是**派生的,不是维护的** —— 从 work 根里实际存在的单元生成,`--check` 比对
# (验证面第①档:生成 + 构建期比对)。人手维护的索引必然漂,而漂了不会有信号。

def manifest_root(explicit=None):
    """WorkItem manifest 的来源目录。

    ⚠️ `explicit` 给了就**只认它** —— 给了一个不存在的路径却悄悄回落到默认源,
    是"你以为在查 A、其实在查 B"的静默错答案。不存在就返回 None(= 够不到,可见)。
    """
    if explicit:
        return os.path.abspath(explicit) if os.path.isdir(explicit) else None
    home = os.environ.get("HERMES_HOME")
    for candidate in (os.environ.get("OC_WORKITEM_ROOT"),
                      os.path.join(home, "projects") if home else None,
                      os.path.join(HERE, "..", "..", "hermes-home", "projects")):
        if candidate and os.path.isdir(candidate):
            return os.path.abspath(candidate)
    return None


def load_manifest(root, workitem_id):
    if not root:
        return None
    import yaml
    for path in glob.glob(os.path.join(root, "*", "workitems", workitem_id + ".yaml")):
        with open(path, encoding="utf-8") as stream:
            return yaml.safe_load(stream) or {}
    return None


def iter_units(root):
    """遍历 `<root>/<user>/<project>/<wi_id>-<slug>/`。"""
    for path in sorted(glob.glob(os.path.join(root, "*", "*", "wi_*"))):
        if not os.path.isdir(path):
            continue
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        user, project, name = rel.split("/", 2)
        parsed = UNIT_DIR.fullmatch(name)
        yield {"path": path, "rel": rel, "user": user, "project": project,
               "name": name, "id": parsed.group("id") if parsed else None,
               "slug": parsed.group("slug") if parsed else None,
               "ref": "work://%s/%s" % (project, name)}


def _unit_docs(unit):
    out = []
    for path in sorted(glob.glob(os.path.join(unit["path"], "**", "*.md"), recursive=True)):
        out.append(os.path.relpath(path, unit["path"]).replace(os.sep, "/"))
    return out


def is_shared(manifest):
    """这个单元该不该在总线上。

    真相是 manifest 的 `context.shared_at`(已经推过) —— **不是**重算推送判据。
    判据回答"要不要推",`shared_at` 回答"推没推";索引记的是后者,否则索引会声称
    一个从没被推过的单元在总线上。
    """
    return bool(((manifest or {}).get("context") or {}).get("shared_at"))


def build_index(root, manifests=None):
    """从**实际存在的单元**生成索引。够不到 manifest 的单元照样列出,但标 `pinned: null`。"""
    manifest_dir = manifest_root(manifests)
    entries, degraded = [], 0
    for unit in iter_units(root):
        if unit["id"] is None:
            continue
        manifest = load_manifest(manifest_dir, unit["id"])
        if manifest is None:
            degraded += 1
        context = (manifest or {}).get("context") or {}
        entries.append({
            "ref": unit["ref"],
            "user": unit["user"],
            "workitem_ref": "workitem://%s/%s" % (unit["project"], unit["id"]),
            # ★ 钉住推送当时的版本 —— 陈旧检测唯一的抓手。
            "pinned_revision": context.get("shared_revision"),
            "shared": is_shared(manifest),
            "origin_hand_ref": context.get("origin_hand_ref"),
            "locations": list(context.get("locations") or []),
            "shared_at": context.get("shared_at"),
            "title": (manifest or {}).get("title"),
            "docs": _unit_docs(unit),
        })
    return {"schema_version": 1, "generated_from": "work-root",
            "units": entries, "_degraded": degraded, "_manifest_root": manifest_dir}


def render_index(index):
    import yaml
    body = {k: v for k, v in index.items() if not k.startswith("_")}
    return ("# 生成物 —— 由 create-workitem-context.py --index 从 work 根派生。**不要手改**。\n"
            "# 手改会被 --check 判为漂移;要改内容改单元或 WorkItem,然后重跑。\n"
            + yaml.safe_dump(body, allow_unicode=True, sort_keys=False))


def refresh_derived(root, manifests=None):
    """把**两个派生物一起**刷新:`index.yaml` 与 `.gitignore`。

    ★ 必须是一个函数。曾经 create 只刷索引、不刷 `.gitignore` —— 于是一个刚建出来的
    本地单元**没有任何忽略规则**,一次 `git add -A` 就会把它推上一个连暴露机都能 clone 的仓。
    两个派生物同源(同一份 index),就必须同时落盘,否则它们之间会漂。
    """
    index = build_index(root, manifests)
    os.makedirs(root, exist_ok=True)
    index_path = os.path.join(root, INDEX_NAME)
    with open(index_path, "w", encoding="utf-8") as stream:
        stream.write(render_index(index))
    ignore_path = os.path.join(root, ".gitignore")
    with open(ignore_path, "w", encoding="utf-8") as stream:
        stream.write(render_gitignore(index))
    return {"path": index_path, "ignore_path": ignore_path, "units": len(index["units"]),
            "shared": sum(1 for u in index["units"] if u["shared"]),
            "degraded": index["_degraded"]}


def render_gitignore(index):
    """生成 `.gitignore`:**没推过的单元不进 git**(ADR 0096 §4「不跨机一个字节都不出本地」)。

    为什么必须是生成的:靠人记得别 `git add` 那些本地单元 = 必漏一次,而漏一次就是把
    本不该出本地的上下文推上了一个暴露机也能 clone 的仓。**生成的规则不会忘。**
    """
    lines = ["# 生成物 —— create-workitem-context.py --index 派生。不要手改。",
             "# 规则:默认全忽略,只放行 context.shared_at 已经写过的单元(= 真的推过的)。",
             "/*/", "!" + INDEX_NAME, "!.gitignore"]
    for unit in index["units"]:
        if not unit["shared"]:
            continue
        user, _, rest = unit["ref"][len("work://"):].partition("/")
        # ref 里是 project/unit;user 在条目上
        project, unit_name = unit["ref"][len("work://"):].split("/", 1)
        lines += ["!/%s/" % unit["user"],
                  "!/%s/%s/" % (unit["user"], project),
                  "!/%s/%s/%s/" % (unit["user"], project, unit_name),
                  "!/%s/%s/%s/**" % (unit["user"], project, unit_name)]
    return "\n".join(lines) + "\n"


def check(root, manifests=None):
    """三道检查(ADR 0096 §5)。

    1. **索引 in-sync** —— `index.yaml` == 从实际单元重新生成的结果;
    2. **生成块不漂** —— 单元内 `OC:GEN` 块 == 从 manifest 重新渲染(ADR 0095);
    3. ★ **陈旧** —— 钉住的版本 < manifest 现值 ⇒ 总线上那份上下文过期了。

    够不到 manifest 时降级为「形检 + 索引 in-sync」,并**明说降级** ——
    `hermes-home` 不进 git,CI 上读不到 manifest 属正常。静默通过才是错的。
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
        # ★ 第 3 道:陈旧
        context = (manifest or {}).get("context") or {}
        pinned, current = context.get("shared_revision"), (manifest or {}).get("revision")
        if pinned and current and current > pinned:
            stale.append("%s: 总线上那份钉在第 %s 版,WorkItem 已到第 %s 版 —— 上下文过期"
                         % (unit["ref"], pinned, current))

    # 第 1 道:索引 in-sync
    #
    # ⚠️ 分档,理由同内容比对:索引的多数字段(pinned_revision / shared / title / locations)
    #    **派生自 manifest**。够不到 manifest 时重新生成必然与已提交的那份不同 ——
    #    此时做全文比对就是**假红**。降级为**成员比对**:磁盘上的单元与索引里的条目
    #    必须一一对应(不漏、无幽灵),这一条不依赖 manifest,任何机器上都成立。
    #    判据是**逐单元**的(`_degraded > 0`),不是"整个 manifest 源在不在" ——
    #    源在、但某个单元的 manifest 不在,重新生成同样会失真。
    index_path = os.path.join(root, INDEX_NAME)
    on_disk = {unit["ref"] for unit in iter_units(root) if unit["id"]}
    if not os.path.isfile(index_path):
        if on_disk:
            problems.append("%s 缺失 —— 有单元却没有索引,跨机就找不到它们" % INDEX_NAME)
    elif manifest_dir is None or build_index(root, manifests)["_degraded"]:
        import yaml
        try:
            listed = {entry.get("ref") for entry
                      in (yaml.safe_load(open(index_path, encoding="utf-8")) or {}).get("units") or []}
        except yaml.YAMLError as error:
            listed = None
            problems.append("%s 不是合法 YAML:%s" % (INDEX_NAME, error))
        if listed is not None:
            for missing in sorted(on_disk - listed):
                problems.append("%s 漏了单元 %s —— 跨机就找不到它" % (INDEX_NAME, missing))
            for ghost in sorted(listed - on_disk):
                problems.append("%s 里有幽灵条目 %s(磁盘上没有)" % (INDEX_NAME, ghost))
    else:
        expected = render_index(build_index(root, manifests))
        with open(index_path, encoding="utf-8") as stream:
            if stream.read() != expected:
                problems.append("%s 与实际单元漂移 —— 索引是派生物,重跑 --index" % INDEX_NAME)
        expected_ignore = render_gitignore(build_index(root, manifests))
        ignore_path = os.path.join(root, ".gitignore")
        actual_ignore = (open(ignore_path, encoding="utf-8").read()
                         if os.path.isfile(ignore_path) else "")
        if actual_ignore != expected_ignore:
            # 它决定"哪些单元能进 git" —— 漂了就是**该留本地的可能被推出去**。
            problems.append(".gitignore 与索引漂移 —— 它决定哪些单元能进 git,重跑 --index")
    return {"problems": problems, "content_checked": checked, "shape_only": degraded,
            "stale": stale, "manifest_root": manifest_dir, "missing_root": False}


def backfill(root, manifests=None, statuses=("active",)):
    """给存量 WorkItem 补物化。**显式动作,不在任何自动路径上。**"""
    import yaml
    manifest_dir = manifest_root(manifests)
    if not manifest_dir:
        raise ContextError("找不到 WorkItem manifest 目录(给 --manifests 或设 HERMES_HOME)")
    done = []
    for path in sorted(glob.glob(os.path.join(manifest_dir, "*", "workitems", "wi_*.yaml"))):
        with open(path, encoding="utf-8") as stream:
            manifest = yaml.safe_load(stream) or {}
        if manifest.get("status") not in statuses:
            continue
        root_ref = str((manifest.get("context") or {}).get("root_ref") or "")
        parsed = UNIT_DIR.fullmatch(os.path.basename(root_ref.rstrip("/")))
        if not parsed:
            continue
        project = str(manifest.get("project_ref") or "").replace("project://", "", 1)
        owner = str(manifest.get("created_by_ref") or "").split("://")[-1] or DEFAULT_USER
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
    parser.add_argument("--root", help="手侧 work 根(默认 $OC_WORK_ROOT 或 ~/.oc/work)")
    parser.add_argument("--user", default=DEFAULT_USER, help="归属用户目录(默认 $OC_USER)")
    parser.add_argument("--from-json", dest="from_json", metavar="PATH|-",
                        help="WorkItem manifest JSON(`workitem_get` 的返回体或其 .workitem);"
                             "不给则只铺模板、不生成正文")
    parser.add_argument("--index", action="store_true",
                        help="从实际单元重新生成 index.yaml 与 .gitignore(派生物)")
    parser.add_argument("--check", action="store_true",
                        help="三道检查:索引 in-sync · 生成块不漂 · 总线那份陈旧没有")
    parser.add_argument("--backfill", action="store_true", help="给存量 active WorkItem 补物化")
    parser.add_argument("--manifests", help="WorkItem manifest 根目录(默认 HERMES_HOME/projects)")
    args = parser.parse_args(argv)
    root = work_root(args.root)

    try:
        if args.check:
            result = check(root, args.manifests)
            if result.get("missing_root"):
                print("PASS 本机还没有 work 根(%s)—— 尚未物化过任何单元" % root)
                return 0
            for problem in result["problems"]:
                print("ERROR %s" % problem)
            for line in result["stale"]:
                # 陈旧是**独立一档**:它不是格式错,是"你正在用旧上下文干活"。
                print("STALE %s" % line)
            if result["shape_only"]:
                print("NOTE %d 份文档只做了形检 —— 够不到 WorkItem manifest%s"
                      % (result["shape_only"],
                         "(hermes-home 不进 git,CI 上属正常)"
                         if not result["manifest_root"] else ""))
            if result["problems"] or result["stale"]:
                return 1
            print("PASS work 单元(内容比对 %d 份 / 形检 %d 份 / 无陈旧)"
                  % (result["content_checked"], result["shape_only"]))
            return 0

        if args.index:
            written = refresh_derived(root, args.manifests)
            print("index: %s(%d 个单元,其中 %d 个在总线上)"
                  % (written["path"], written["units"], written["shared"]))
            print("gitignore: %s —— 未推送的单元不进 git" % written["ignore_path"])
            if written["degraded"]:
                print("NOTE %d 个单元够不到 manifest,pinned_revision 留空" % written["degraded"])
            return 0

        if args.backfill:
            units = backfill(root, args.manifests)
            print("backfilled %d units" % len(units))
            for unit in units:
                print("  %s (+%d new, %d refreshed)"
                      % (unit["path"], len(unit["created"]), len(unit["refreshed"])))
            refresh_derived(root, args.manifests)
            return 0

        if not args.workitem_ref or not args.slug:
            parser.error("workitem_ref 与 slug 必填(除非用 --index / --check / --backfill)")
        manifest = _read_json(args.from_json) if args.from_json else None
        if isinstance(manifest, dict) and "workitem" in manifest:
            manifest = manifest["workitem"]        # 直接吞 `workitem_get` 的整个返回体
        result = create(root, args.workitem_ref, args.slug, manifest, user=args.user)
        refresh_derived(root, args.manifests)      # 索引 + .gitignore 恒随单元一起刷,不给人漏掉的机会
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
