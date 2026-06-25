"""github adapter —— 骑 dogsheep/github-to-sqlite,把 repo/commit/CI 拉成 SQLite 再摘。

真实链:github-to-sqlite(需 GH token,从 .env)→ github.db → 本 adapter 读出
active_projects + last_commit + CI health → reduce 成 workspace.schema 的一部分。
"""
from __future__ import annotations
import sqlite3
from .base import Adapter, VENDOR


class GithubAdapter(Adapter):
    provider = "github"

    def collect(self, source: dict) -> dict:
        # github-to-sqlite 产出的库;路径由 source 指定,默认 vendor 工作区
        db = self.require_path(
            (source.get("input") or {}).get("db", VENDOR / "github.db"),
            "github-to-sqlite 库(先跑 github-to-sqlite repos github.db <user>)",
        )
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            rows = con.execute(
                "select full_name, pushed_at from repos order by pushed_at desc limit 50"
            ).fetchall()
        finally:
            con.close()
        return {
            "provider": self.provider,
            "repos": [{"repo": r[0], "last_commit": r[1]} for r in rows],
        }
