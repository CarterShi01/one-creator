"""Small heterogeneous source router over public APIs and Hermes Hub."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile
from urllib.parse import quote, urlencode, urlsplit

from .public_http import public_url, read_json, read_public
from .registry import DiscoverySourceAdapter, DiscoverySourceRegistry


class DiscoverySources:
    def __init__(self, *, hub_python: str | None = None, hub_root: str | None = None,
                 hermes=None, registry: DiscoverySourceRegistry | None = None,
                 include_hermes_hub: bool = True):
        self.hub_root = hub_root or os.environ.get("OC_TEAM_HUB_ROOT", "")
        self.hub_python = hub_python or os.environ.get("OC_TEAM_HUB_PYTHON", "")
        if hermes is None and include_hermes_hub:
            from hermes.instances.team.client import TeamHermesClient
            hermes = TeamHermesClient()
        self.hermes = hermes
        self.include_hermes_hub = bool(include_hermes_hub)
        self.registry = registry or DiscoverySourceRegistry()
        if registry is None:
            self._register_defaults()

    def _register_defaults(self) -> None:
        hub_status = lambda: ("ready" if (self.hub_python and self.hub_root)
                              or self.hermes.descriptor()["status"] == "configured"
                              else "unavailable")
        adapters = [
            DiscoverySourceAdapter("team-curated", "团队已有收集", self._search_curated, None),
            DiscoverySourceAdapter("mcp-registry", "MCP Registry", self._search_mcp, self._resolve_mcp),
            DiscoverySourceAdapter("github", "GitHub", self._search_github,
                                   self._resolve_public,
                                   resolve_component=self._resolve_public_component),
            DiscoverySourceAdapter("npm-registry", "npm Registry", self._search_npm, self._resolve_npm),
            DiscoverySourceAdapter("url", "公开链接", None, self._resolve_public,
                                   resolve_component=self._resolve_public_component),
        ]
        if self.include_hermes_hub:
            adapters.insert(-1, DiscoverySourceAdapter(
                "hermes-hub", "Hermes Skills Hub", self._search_hub,
                self._resolve_hub, hub_status,
            ))
        for adapter in adapters:
            self.registry.register(adapter)

    def descriptors(self) -> list[dict]:
        return self.registry.descriptors()

    async def _hub(self, command: dict) -> dict:
        if self.hermes.descriptor()["status"] == "configured":
            return await asyncio.to_thread(self.hermes.hub, command)
        if not self.hub_python or not self.hub_root:
            raise RuntimeError("Hermes Hub 独立进程未配置")
        bridge = Path(__file__).resolve().parents[5] / "hermes/integrations/skills_hub/bridge.py"
        with tempfile.TemporaryDirectory(prefix="oc-team-hub-") as home:
            environment = {key: value for key, value in os.environ.items()
                           if key in {"PATH", "LANG", "SSL_CERT_FILE", "SSL_CERT_DIR"}}
            environment.update({"HERMES_HOME": home, "PYTHONPATH": self.hub_root,
                                "PYTHONUNBUFFERED": "1"})
            process = await asyncio.create_subprocess_exec(
                self.hub_python, str(bridge), cwd=home, env=environment,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                output, _ = await asyncio.wait_for(process.communicate(json.dumps(command).encode()), 90)
            except BaseException:
                if process.returncode is None:
                    process.kill()
                await process.wait()
                raise
            if process.returncode:
                raise RuntimeError("Hermes Hub 查询失败，请稍后重试或使用直接链接")
            if len(output) > 2_000_000:
                raise ValueError("Hub 产物超出 2 MB 限制")
            return json.loads(output)

    async def search(self, source: str, query: str, kind: str) -> list[dict]:
        adapter = self.registry.get(source)
        if adapter.search is None:
            raise ValueError("该来源不支持搜索")
        return await adapter.search(query, kind)

    async def resolve(self, item: dict) -> dict:
        adapter = self.registry.get(str(item.get("source") or ""))
        if adapter.resolve is None:
            raise ValueError("该来源只提供溯源索引，不能直接固定内容")
        return await adapter.resolve(item)

    async def resolve_component(self, item: dict, component: dict) -> dict:
        """Materialize one component from a catalogued source pack."""
        adapter = self.registry.get(str(item.get("source") or ""))
        if adapter.resolve_component is None:
            raise ValueError("该来源不支持按组件固定")
        return await adapter.resolve_component(item, component)

    async def _resolve_public_component(self, item: dict, component: dict) -> dict:
        """Materialize a component declared by a public source adapter."""
        metadata = item.get("metadata") or {}
        repo = str(metadata.get("repository") or "")
        sha = str(item.get("revision") or metadata.get("commit") or "")
        paths = component.get("files") or []
        root = str(component.get("root") or "")
        if (not re.fullmatch(r"[\w.-]+/[\w.-]+", repo)
                or not re.fullmatch(r"[a-f0-9]{40}", sha)
                or not isinstance(paths, list) or not 1 <= len(paths) <= 50
                or any(not isinstance(path, str)
                       or (root == "." and "/" in path)
                       or (root != "." and not path.startswith(root + "/"))
                       for path in paths)):
            raise ValueError("仓库组件清单无效，请重新读取来源")
        raw_files = await asyncio.gather(*(asyncio.to_thread(
            read_public,
            f"https://raw.githubusercontent.com/{repo}/{sha}/{quote(path, safe='/')}",
            maximum=256_000,
        ) for path in paths))
        files = {str(PurePosixPath(path).relative_to(root)): base64.b64encode(raw).decode()
                 for path, raw in zip(paths, raw_files)}
        return {"files": files, "revision": sha, "materialization": "component",
                "kind": str(component.get("kind") or "skill"),
                "selected_component": {key: component[key] for key in
                    ("component_id", "name", "kind", "root") if key in component}}

    async def _search_curated(self, query: str, kind: str) -> list[dict]:
        registry = Path(__file__).resolve().parents[5] / "docs/reference/team-sources/sources.yaml"
        import yaml
        values = yaml.safe_load(registry.read_text(encoding="utf-8")).get("sources") or []
        terms = [part.casefold() for part in query.split() if part]
        rows = []
        for value in values:
            haystack = " ".join(str(value.get(key) or "") for key in ("id", "repository", "note")).casefold()
            kinds = {resource for face in value.get("mined_for") or [] for resource in face.get("kinds") or []}
            if terms and not all(term in haystack for term in terms):
                continue
            if kind not in {"any", "repository"} and kinds and kind not in kinds:
                continue
            repository = str(value.get("repository") or "")
            url = "https://" + repository if repository.startswith("github.com/") else (
                "" if repository.startswith("local:") else repository)
            rows.append({"source": "team-curated", "locator": value["id"],
                "kind": sorted(kinds)[0] if kinds else "repository", "name": value["id"],
                "description": str(value.get("note") or ""), "url": url,
                "metadata": {"status": value.get("status"), "ref": value.get("ref"),
                             "license": value.get("license"), "kinds": sorted(kinds)}})
        return rows[:12]

    async def _search_hub(self, query: str, kind: str) -> list[dict]:
        if kind not in {"any", "skill", "plugin"}:
            return []
        value = await self._hub({"operation": "search", "query": query})
        return [{"source": "hermes-hub", "locator": row["identifier"],
                 "upstream_source": {"skills.sh": "skills-sh"}.get(row["source"], row["source"]),
                 "kind": "skill", "name": row["name"], "description": row["description"],
                 "url": "https://github.com/" + row["repo"] if row.get("repo") else "",
                 "metadata": row} for row in value["results"]]

    async def _search_mcp(self, query: str, kind: str) -> list[dict]:
        if kind not in {"any", "mcp", "tool"}:
            return []
        value = await asyncio.to_thread(read_json, "https://registry.modelcontextprotocol.io/v0.1/servers?" + urlencode({"search": query, "limit": 12, "version": "latest"}))
        return [{"source": "mcp-registry", "locator": row["server"]["name"], "kind": "mcp",
                 "name": row["server"].get("title") or row["server"]["name"],
                 "description": row["server"].get("description", ""),
                 "url": (row["server"].get("repository") or {}).get("url", ""),
                 "metadata": row["server"]} for row in value.get("servers", [])[:12]]

    async def _search_github(self, query: str, kind: str) -> list[dict]:
        terms = query + ({"skill": " SKILL.md", "plugin": " agent plugin", "role": " agent roles", "mcp": " mcp", "tool": ""}.get(kind, ""))
        value = await asyncio.to_thread(read_json, "https://api.github.com/search/repositories?" + urlencode({"q": terms, "per_page": 12}))
        return [{"source": "github", "locator": row["html_url"],
                 "kind": kind if kind != "any" else "repository", "name": row["full_name"],
                 "description": row.get("description") or "", "url": row["html_url"],
                 "metadata": {"stars": row["stargazers_count"], "license": row.get("license"),
                              "updated_at": row.get("updated_at")}}
                for row in value.get("items", [])]

    async def _search_npm(self, query: str, kind: str) -> list[dict]:
        if kind not in {"any", "mcp", "tool", "plugin"}:
            return []
        terms = query + (" mcp" if kind in {"any", "mcp"} else "")
        value = await asyncio.to_thread(read_json, "https://registry.npmjs.org/-/v1/search?" + urlencode({"text": terms, "size": 12}))
        return [{"source": "npm-registry", "locator": row["package"]["name"],
                 "kind": "mcp" if kind in {"any", "mcp"} else kind,
                 "name": row["package"]["name"],
                 "description": row["package"].get("description") or "",
                 "url": (row["package"].get("links") or {}).get("repository")
                        or (row["package"].get("links") or {}).get("npm", ""),
                 "metadata": {"version": row["package"].get("version"),
                              "publisher": (row["package"].get("publisher") or {}).get("username"),
                              "score": row.get("score")}}
                for row in value.get("objects", [])]

    async def _resolve_hub(self, item: dict) -> dict:
        upstream = item.get("upstream_source")
        if upstream not in {"official", "github", "skills-sh", "clawhub", "claude-marketplace", "lobehub", "hermes-index"}:
            raise ValueError("此 Hub 来源请使用公开链接导入")
        result = await self._hub({"operation": "fetch", "source": upstream,
                                  "identifier": item["locator"]})
        return {**result, "revision": "content-addressed", "materialization": "bundle"}

    async def _resolve_mcp(self, item: dict) -> dict:
        metadata = item["metadata"]
        version = str(metadata.get("version") or "")
        if not version:
            raise ValueError("Registry 未提供可固定的版本")
        value = await asyncio.to_thread(read_json, "https://registry.modelcontextprotocol.io/v0.1/servers/" + quote(item["locator"], safe="") + "/versions/" + quote(version, safe=""))
        return self._document("server.json", json.dumps(value, ensure_ascii=False, indent=2), version)

    async def _resolve_npm(self, item: dict) -> dict:
        value = await asyncio.to_thread(read_json, "https://registry.npmjs.org/" + quote(str(item["locator"]), safe="") + "/latest")
        version = str(value.get("version") or "")
        if not version:
            raise ValueError("npm Registry 未提供可固定的版本")
        return self._document("package.json", json.dumps(value, ensure_ascii=False, indent=2), version)

    async def _resolve_public(self, item: dict) -> dict:
        url = public_url(str(item["locator"]))
        parts = urlsplit(url)
        if parts.hostname == "github.com":
            segments = parts.path.strip("/").split("/")
            if len(segments) < 2 or not all(re.fullmatch(r"[\w.-]+", segment) for segment in segments[:2]):
                raise ValueError("请提供 GitHub 仓库或文件链接")
            repo = "/".join(segments[:2])
            ref = segments[3] if len(segments) >= 5 and segments[2] in {"blob", "tree"} else "HEAD"
            commit = await asyncio.to_thread(read_json, f"https://api.github.com/repos/{repo}/commits/{quote(ref, safe='')}")
            sha = commit["sha"]
            if len(segments) >= 5 and segments[2] == "blob":
                relative = "/".join(segments[4:])
                raw = await asyncio.to_thread(read_public, f"https://raw.githubusercontent.com/{repo}/{sha}/{quote(relative, safe='/')}")
                return self._document(PurePosixPath(relative).name, raw.decode("utf-8"), sha)
            meta = await asyncio.to_thread(read_json, f"https://api.github.com/repos/{repo}")
            tree = await asyncio.to_thread(read_json,
                f"https://api.github.com/repos/{repo}/git/trees/{sha}?recursive=1")
            if tree.get("truncated"):
                raise ValueError("仓库目录过大且来源清单不完整，请提供具体 Skill 目录")
            blobs = [str(row.get("path") or "") for row in tree.get("tree", [])
                     if row.get("type") == "blob"]
            roots = sorted({str(PurePosixPath(path).parent) for path in blobs
                            if PurePosixPath(path).name == "SKILL.md"})
            components = []
            for root in roots[:80]:
                files = ([path for path in blobs if "/" not in path] if root == "."
                         else [path for path in blobs if path.startswith(root + "/")])
                if 1 <= len(files) <= 50:
                    component_id = "skill_" + hashlib.sha256(
                        (repo + ":" + root).encode()).hexdigest()[:20]
                    components.append({"component_id": component_id,
                        "name": (repo.split("/")[-1] if root == "."
                                 else PurePosixPath(root).name), "kind": "skill",
                        "root": root, "files": files,
                        "maturity": "in-progress" if "/in-progress/" in "/" + root + "/"
                                    else "deprecated" if "/deprecated/" in "/" + root + "/"
                                    else "published"})
            document = self._document("repository.json", json.dumps({
                "repository": {"full_name": meta.get("full_name"),
                               "description": meta.get("description"),
                               "license": meta.get("license"),
                               "html_url": meta.get("html_url")},
                "commit": sha, "components": len(components),
            }, ensure_ascii=False, indent=2), sha)
            return {**document, "kind": "plugin" if components else "repository",
                    "materialization": "component-catalog" if components else "document",
                    "components": components,
                    "metadata": {"repository": repo, "commit": sha}}
        raw = await asyncio.to_thread(read_public, url)
        return self._document(PurePosixPath(parts.path).name or "source.txt", raw.decode("utf-8"), "content-addressed")

    @staticmethod
    def _document(name: str, body: str, revision: str) -> dict:
        return {"files": {name: base64.b64encode(body.encode()).decode()}, "revision": revision,
                "materialization": "document", "metadata": {}}
