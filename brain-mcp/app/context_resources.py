"""MCP **Resources** adapter over the Context reader (ADR 0085 ⑤).

为什么是 Resources 而不是 Tool:`context_read` 此前被实现成 MCP **Tool**,于是凡 Resources
白送的东西都得手写 —— `resources/list` 的可发现性、`annotations`(audience/priority/
lastModified)、Resource Template、订阅、client 缓存协商。**不是缺功能,是用错原语,
所以功能得自己造**;每一次手造都长出一条自造词汇。本模块把原语换回来。

三条边界,写在最前面防止后来者踩:

1. **fail-closed 同貌(ADR 0078,不变)**:scheme 未注册 · 语法不合 · 承载未实现 ·
   调用方看不见的对象 —— 四者一律 `ResourceNotFound`,不泄漏存在性。
   ⚠️ 但**读门本身坏了 ≠ 对象不存在**:那是部署故障,原样上抛,不得伪装成 not_found。
2. **两个 audience 不是一回事**(命名碰撞,别读串):
     · MCP `annotations.audience` ∈ {user, assistant}  —— 这份内容**给谁看**
     · OC 的 `visibility`         ∈ {founder, partner} —— 调用方**有权看什么**(旧名 audience)
   本模块一律用 `visibility` 指后者。
3. **能枚举的才进 `resources/list`**:memory 是有界精选,可以枚举;repo/runlog/artifact
   是参数化家族(一个项目几千个文件),只出 Resource Template。这正是 MCP 把
   `resources/list` 与 `resources/templates/list` 分开的原因。
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

import _repo
import context_reader
import resource_contract as RESOURCE


ResourceNotFound = RESOURCE.ResourceNotFound


_MIME_BY_SUFFIX = {".md": "text/markdown", ".jsonl": "application/x-ndjson",
                   ".yaml": "application/yaml", ".yml": "application/yaml",
                   ".json": "application/json", ".py": "text/x-python"}

# 全局记忆的三个具名文件 —— 闭集,与 context_api 的 {name} 形检同源。
_GLOBAL_MEMORY = ("MEMORY.md", "USER.md", "global-notes.md")


def _api():
    return _repo.context_api()


def templates():
    """`resources/templates/list`。声明源是 `context/api.py`,本模块不自持语法。"""
    return [{k: v for k, v in item.items() if k not in ("carrier", "carrier_status", "visibility", "status")}
            for item in _api().resource_templates()]


class ContextResources:
    def __init__(self, principal, role, *, reader=None):
        self.principal = str(principal or "").strip().lower()
        self.role = str(role or "").strip().lower()
        self._reader = reader

    def reader(self):
        if self._reader is None:
            self._reader = context_reader.ContextReader(self.principal, self.role)
        return self._reader

    # ── resources/list ────────────────────────────────────────────────────
    def list_(self, *, visibility="founder", allowed_project_refs=None):
        """只列**可枚举**的资源。参数化家族走 templates()。

        MCP 规范允许结果随授权变化(*"MAY vary by the authorization presented on the
        request"*),所以按 visibility 收窄不是违规,是 spec 明许的用法。
        """
        reader = self.reader()
        visible = reader._visible_projects(visibility, allowed_project_refs)
        out = []
        if visibility == "founder" and self.role == "cockpit":
            for name in _GLOBAL_MEMORY:
                out.append({
                    "uri": "memory://global/%s" % name,
                    "name": "global-memory-%s" % name[:-3].lower(),
                    "title": "全局记忆 · %s" % name,
                    "mimeType": "text/markdown",
                    "annotations": {"audience": ["assistant"], "priority": 0.9},
                })
        for slug in sorted(visible):
            out.append({
                "uri": "memory://project/%s" % slug,
                "name": "project-memory-%s" % slug,
                "title": "项目记忆 · %s" % slug,
                "mimeType": "text/markdown",
                "annotations": {"audience": ["assistant"], "priority": 0.7},
            })
        out.extend(self.reader().desk_resources().list_(visibility=visibility)["resources"])
        return {"resources": out}

    # ── resources/read ────────────────────────────────────────────────────
    def read(self, uri, *, visibility="founder", allowed_project_refs=None,
             byte_budget=context_reader.DEFAULT_BUDGET):
        """单个 ref → MCP `contents`。四种失败一个外观(ADR 0078)。"""
        parsed = _api().parse_ref(uri)
        if parsed is None:                      # 未注册 scheme / 语法不合
            raise ResourceNotFound(uri)
        result = self.reader().read([uri], audience=visibility,
                                    allowed_project_refs=allowed_project_refs,
                                    byte_budget=byte_budget)
        item = (result.get("items") or [None])[0]
        if not item or item.get("error"):       # 承载未实现 / 无权 / 不存在
            raise ResourceNotFound(uri)
        return {"contents": [self._content(uri, item, parsed)]}

    def _content(self, uri, item, parsed):
        block = {"uri": uri,
                 "mimeType": item.get("content_type") or self._mime(parsed),
                 "text": item.get("content")}
        if block["text"] is None:               # Artifact:多段,序列化成一块
            import json
            block["text"] = json.dumps(
                {k: v for k, v in item.items() if k not in ("ref", "bytes")},
                ensure_ascii=False, indent=2)
        annotations = self._annotations(uri, parsed)
        modified = self._last_modified(item, parsed)
        if modified:
            annotations["lastModified"] = modified
        block["annotations"] = annotations
        if item.get("truncated"):
            # 截断必须如实说 —— 静默截断会让接收方以为自己读全了。
            block["_meta"] = {"one-creator/truncated": True,
                              "one-creator/bytes": item.get("bytes")}
        return block

    def _mime(self, parsed):
        path = parsed["params"].get("path") or parsed["params"].get("entry") or ""
        return _MIME_BY_SUFFIX.get(os.path.splitext(path)[1], "text/plain")

    def _annotations(self, uri, parsed):
        for template in _api().resource_templates():
            if template["uriTemplate"] == parsed["template"]:
                return dict(template.get("annotations") or {})
        # memory://<project> 简写没有独立模板,借项目记忆那条的标注。
        return {"audience": ["assistant"], "priority": 0.7}

    def _last_modified(self, item, parsed):
        """跨时间断判新鲜度用的 MCP 原生字段。取不到就不写 —— 不编造时间戳。"""
        if item.get("mtime_ns") is not None:
            stamp = datetime.fromtimestamp(
                item["mtime_ns"] / 1_000_000_000, tz=timezone.utc)
            return stamp.isoformat(timespec="seconds").replace("+00:00", "Z")
        path = self._local_path(item, parsed)
        if not path or not os.path.isfile(path):
            return None
        stamp = datetime.fromtimestamp(os.path.getmtime(path), tz=timezone.utc)
        return stamp.isoformat(timespec="seconds").replace("+00:00", "Z")

    def _local_path(self, item, parsed):
        reader = self.reader()
        params = parsed["params"]
        if parsed["scheme"] == "repo":
            resolved = reader._repo_path(
                "repo://%s/%s" % (params["project"], params["path"]),
                {params["project"]})
            return str(resolved) if resolved else None
        if parsed["scheme"] == "runlog":
            base = os.path.join(reader.runlog_root, params["project"])
            for candidate in ([params["entry"]] if os.path.splitext(params["entry"])[1]
                              else [params["entry"] + ".md", params["entry"] + ".jsonl"]):
                full = os.path.join(base, candidate)
                if os.path.isfile(full):
                    return full
        return None
