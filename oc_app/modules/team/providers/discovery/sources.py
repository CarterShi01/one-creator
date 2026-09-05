"""Small heterogeneous source router over public APIs and Hermes Hub."""

from __future__ import annotations

import asyncio
import base64
import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile
from urllib.parse import quote, urlencode, urlsplit

from .public_http import public_url, read_json, read_public


class DiscoverySources:
    def __init__(self, *, hub_python: str | None = None, hub_root: str | None = None, hermes=None):
        self.hub_root = hub_root or os.environ.get("OC_TEAM_HUB_ROOT", "")
        self.hub_python = hub_python or os.environ.get("OC_TEAM_HUB_PYTHON", "")
        if hermes is None:
            from hermes.api.team_ops_client import TeamHermesClient
            hermes = TeamHermesClient()
        self.hermes = hermes

    def descriptors(self) -> list[dict]:
        return [
            {"id": "team-curated", "label": "团队已有收集", "status": "ready", "search": True, "resolve": False},
            {"id": "mcp-registry", "label": "MCP Registry", "status": "ready", "search": True, "resolve": True},
            {"id": "github", "label": "GitHub", "status": "ready", "search": True, "resolve": True},
            {"id": "hermes-hub", "label": "Hermes Skills Hub", "status": "ready" if (self.hub_python and self.hub_root) or self.hermes.descriptor()["status"] == "configured" else "unavailable", "search": True, "resolve": True},
            {"id": "url", "label": "公开链接", "status": "ready", "search": False, "resolve": True},
        ]

    async def _hub(self, command: dict) -> dict:
        if self.hermes.descriptor()["status"] == "configured":
            return await asyncio.to_thread(self.hermes.hub, command)
        if not self.hub_python or not self.hub_root:
            raise RuntimeError("Hermes Hub 独立进程未配置")
        bridge = Path(__file__).resolve().parents[5] / "hermes/team_ops/hub_bridge.py"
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
        if source == "team-curated":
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
                rows.append({"source": source, "locator": value["id"],
                    "kind": sorted(kinds)[0] if kinds else "repository", "name": value["id"],
                    "description": str(value.get("note") or ""),
                    "url": url,
                    "metadata": {"status": value.get("status"), "ref": value.get("ref"),
                                 "license": value.get("license"), "kinds": sorted(kinds)}})
            return rows[:12]
        if source == "hermes-hub":
            if kind not in {"any", "skill", "plugin"}:
                return []
            value = await self._hub({"operation": "search", "query": query})
            return [{"source": source, "locator": row["identifier"], "upstream_source": {"skills.sh": "skills-sh"}.get(row["source"], row["source"]),
                     "kind": "skill", "name": row["name"], "description": row["description"],
                     "url": "https://github.com/" + row["repo"] if row.get("repo") else "",
                     "metadata": row} for row in value["results"]]
        if source == "mcp-registry":
            if kind not in {"any", "mcp", "tool"}:
                return []
            value = await asyncio.to_thread(read_json, "https://registry.modelcontextprotocol.io/v0.1/servers?" + urlencode({"search": query, "limit": 12, "version": "latest"}))
            return [{"source": source, "locator": row["server"]["name"], "kind": "mcp",
                     "name": row["server"].get("title") or row["server"]["name"],
                     "description": row["server"].get("description", ""),
                     "url": (row["server"].get("repository") or {}).get("url", ""),
                     "metadata": row["server"]} for row in value.get("servers", [])[:12]]
        if source == "github":
            terms = query + ({"skill": " SKILL.md", "plugin": " agent plugin", "role": " agent roles", "mcp": " mcp", "tool": ""}.get(kind, ""))
            value = await asyncio.to_thread(read_json, "https://api.github.com/search/repositories?" + urlencode({"q": terms, "per_page": 12}))
            return [{"source": source, "locator": row["html_url"], "kind": kind if kind != "any" else "repository",
                     "name": row["full_name"], "description": row.get("description") or "",
                     "url": row["html_url"], "metadata": {"stars": row["stargazers_count"],
                     "license": row.get("license"), "updated_at": row.get("updated_at")}}
                    for row in value.get("items", [])]
        raise ValueError("该来源不支持搜索")

    async def resolve(self, item: dict) -> dict:
        source = item["source"]
        if source == "team-curated":
            raise ValueError("已有收集是溯源索引；请打开对应固定资料或其公开仓库后选择具体文件")
        if source == "hermes-hub":
            # Hub URL adapters are not exposed through this seam. Direct URLs use
            # the public-network reader below; source ids come from stored search results.
            upstream = item.get("upstream_source")
            if upstream not in {"official", "github", "skills-sh", "clawhub", "claude-marketplace", "lobehub", "hermes-index"}:
                raise ValueError("此 Hub 来源请使用公开链接导入")
            result = await self._hub({"operation": "fetch", "source": upstream, "identifier": item["locator"]})
            return {**result, "revision": "content-addressed", "materialization": "bundle"}
        if source == "mcp-registry":
            metadata = item["metadata"]
            version = str(metadata.get("version") or "")
            if not version:
                raise ValueError("Registry 未提供可固定的版本")
            value = await asyncio.to_thread(read_json, "https://registry.modelcontextprotocol.io/v0.1/servers/" + quote(item["locator"], safe="") + "/versions/" + quote(version, safe=""))
            return self._document("server.json", json.dumps(value, ensure_ascii=False, indent=2), version)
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
            return self._document("repository.json", json.dumps({"repository": meta, "commit": sha,
                "scope": "reference-only", "next_step": "Select a SKILL.md or use Hermes Hub for a complete bundle."}, ensure_ascii=False, indent=2), sha)
        raw = await asyncio.to_thread(read_public, url)
        return self._document(PurePosixPath(parts.path).name or "source.txt", raw.decode("utf-8"), "content-addressed")

    @staticmethod
    def _document(name: str, body: str, revision: str) -> dict:
        return {"files": {name: base64.b64encode(body.encode()).decode()}, "revision": revision,
                "materialization": "document", "metadata": {}}
