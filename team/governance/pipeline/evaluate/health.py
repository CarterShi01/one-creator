#!/usr/bin/env python3
"""Thin glue for the reuse-vs-write-it-yourself health assessment.

Scores a GitHub repo's objective health (license, stars/forks/issues), feeding
team-builder's reuse decision. Pure stdlib, zero dependencies, hitting a public
API that needs no key.

Usage: health.py <owner/repo>
Output: normalized JSON {repo, license, stars, forks, open_issues, desc, scorecard}
The OpenSSF Scorecard security score is not available from this endpoint; it
needs a separate Scorecard CLI run.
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
    # the whole project key is percent-encoded as one segment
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
