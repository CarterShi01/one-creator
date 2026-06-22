#!/usr/bin/env python3
"""health.py — team-ops-lifecycle「评估 复用vs自写」薄 glue(ADR 0025 · ecosystem-glue-plan ④)。

给一个 GitHub repo 打客观健康信号(license + stars/forks/issues),喂 team-builder 的
"复用 vs 自写"决策门。**纯 stdlib(urllib + json),零依赖**(不需 jq/curl)——前身 health.sh
(2026-06 因 agent 容器无 jq 改写为 python)。打 Google deps.dev 公开 API(免 key)。

用法:  health.py <owner/repo>           例: health.py obra/superpowers
输出:  标准化 JSON {repo, license, stars, forks, open_issues, desc, scorecard}
注:OpenSSF Scorecard 安全分 deps.dev 此端点不给 → 要分跑 Scorecard CLI 兜底(需 PAT)。
"""
import json
import os
import sys
import urllib.parse
import urllib.request

API = os.environ.get("OC_DEPSDEV_API", "https://api.deps.dev")


def main():
    repo = sys.argv[1] if len(sys.argv) > 1 else ""
    if not repo:
        print("用法: health.py <owner/repo>", file=sys.stderr); return 2
    # deps.dev v3:project_key 整体("github.com/owner/repo")percent-encode 成一段(斜杠→%2F)
    pkey = urllib.parse.quote(f"github.com/{repo}", safe="")
    url = f"{API}/v3/projects/{pkey}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "oc-oss-health/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        print(f"✗ deps.dev 不可达或无该 repo({repo})。egress 受限时正常;deploy 重试或上 Scorecard CLI 兜底。",
              file=sys.stderr)
        return 4
    out = {
        "repo": repo,
        "license": d.get("license"),
        "stars": d.get("starsCount"),
        "forks": d.get("forksCount"),
        "open_issues": d.get("openIssuesCount"),
        "desc": d.get("description"),
        "scorecard": "n/a(deps.dev 此端点无;要 OpenSSF 分→跑 scorecard CLI)",
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
