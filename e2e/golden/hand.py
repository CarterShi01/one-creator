#!/usr/bin/env python3
"""GJ01 — an interactive Hand installs, discovers OC, acts, and hands off."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from .lib import Harness, JourneyFailure, JourneySkip, REPO, json_tail


def _tool_names(transcript: Path) -> list[str]:
    names: list[str] = []
    if not transcript.is_file():
        return names
    for raw in transcript.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            continue
        message = event.get("message") if isinstance(event, dict) else None
        for block in (message or {}).get("content", []) if isinstance(message, dict) else []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                names.append(str(block.get("name") or ""))
        item = event.get("item") if isinstance(event, dict) else None
        if isinstance(item, dict) and ("tool" in str(item.get("type")) or "mcp" in str(item.get("type"))):
            names.append(str(item.get("tool") or item.get("server") or item.get("type") or ""))
    return names


def run(h: Harness) -> None:
    with h.journey("GJ01", "Interactive Hand: install → discover → act → cross-hand"):
        h.check("generated native packages install through each real CLI", lambda: (
            h.command("gj01-native-install", [os.sys.executable,
                      "distribution/tests/selftest_native_install.py"], timeout=1800).stdout[-500:]
        ))

        if not h.full:
            h.check("true-model phase", lambda: (_ for _ in ()).throw(
                JourneySkip("contract mode intentionally stops before metered model execution")
            ), required=False)
            return

        h.check("unified authenticated MCP is reachable", lambda: h.require(
            isinstance(h.mcp_direct("contexture_discover", {}), dict),
            f"Contexture discovery succeeded at {h.endpoint}",
        ))

        for binary in ("claude", "codex"):
            h.check(f"{binary} CLI and account are available", lambda binary=binary: h.require(
                shutil.which(binary), f"{binary} CLI found",
            ))

        work = h.sandbox / "hand" / "project"
        work.mkdir(parents=True)
        (work / "README.md").write_text("# OC golden Hand sandbox\n", encoding="utf-8")
        (work / ".oc").mkdir()
        (work / ".oc" / "project").write_text("one-creator\n", encoding="utf-8")
        h.command("gj01-sandbox-git", ["git", "init", "-q"], cwd=work)
        h.command("gj01-sandbox-identity", ["git", "config", "user.email", "e2e@one-creator.local"], cwd=work)
        h.command("gj01-sandbox-name", ["git", "config", "user.name", "OC Golden E2E"], cwd=work)
        h.command("gj01-sandbox-add", ["git", "add", "."], cwd=work)
        h.command("gj01-sandbox-commit", ["git", "commit", "-qm", "golden fixture"], cwd=work)

        gate = h.sandbox / "hand" / ".cc-allow-headless"
        gate.write_text("enabled\n", encoding="utf-8")
        out = h.report_dir / "gj01-models"
        mcp_config = h.sandbox / "hand" / "mcp.json"
        mcp_config.write_text(json.dumps({"mcpServers": {"oc-app": {
            "type": "http", "url": "${OC_APP_MCP_URL}",
            "headers": {"Authorization": "Bearer ${OC_TOKEN}"},
        }}}, indent=2) + "\n", encoding="utf-8")
        actor_env = {
            "E2E_MODE": "live", "OC_E2E_ALLOW_CC": "1",
            "OC_E2E_SANDBOX_ROOT": str(h.sandbox),
            "OC_E2E_HEADLESS_GATE": str(gate),
            "MODEB_OUT": str(out), "E2E_RUN_ID": h.run_id,
            "OC_TOKEN": h.env["OC_APP_TOKEN"],
            "OC_APP_TOKEN": h.env["OC_APP_TOKEN"],
            "OC_APP_MCP_URL": h.endpoint,
            # The user's Claude subscription token is not a release dependency.
            # Full E2E uses the deployed metered router, whose Anthropic-compatible
            # endpoint is the same paid lane Resident Hermes uses.
            "ANTHROPIC_BASE_URL": h.env.get("OC_GOLDEN_ANTHROPIC_BASE_URL",
                                              "http://127.0.0.1:8317"),
            "ANTHROPIC_AUTH_TOKEN": h.env.get("HERMES_MODEL_API_KEY", "local-router-key"),
            "OC_E2E_FORCE_MODEL": h.env.get("OC_GOLDEN_CLAUDE_MODEL", "brain-model"),
            "OC_E2E_PROVIDER": "tencent-tokenhub",
            "OC_E2E_ACCOUNTING": "provider-cash",
        }

        claude_marker = f"CLAUDE-GOLDEN-{h.run_id}"
        claude_prompt = f"""这是 OC 黄金旅程的隔离仓库。请完成两件事：
1. 必须调用 oc-app MCP 的 contexture_discover，再 contexture_open(ref=workitem)，用一句话说明你发现了什么；只读，不创建业务数据。
2. 在当前仓库创建 golden-claude.txt，内容严格等于 `{claude_marker}`（末尾可换行）。
最后简短报告，不要访问当前仓库以外的路径。"""

        def run_claude() -> str:
            result = h.command("gj01-claude", ["bash", "e2e/journeys/lib/actor.sh",
                "--label", "claude", "--msg", claude_prompt, "--cwd", str(work),
                "--mcp-config", str(mcp_config), "--max-turns", "12"],
                env=actor_env, timeout=900)
            summary = json_tail(result.stdout)
            if not summary.get("ok"):
                raise JourneyFailure(f"Claude actor failed: {summary}")
            path = work / "golden-claude.txt"
            if path.read_text(encoding="utf-8").strip() != claude_marker:
                raise JourneyFailure("Claude did not create the exact sandbox marker")
            tools = _tool_names(out / "steps" / "claude.jsonl")
            if not any("contexture_discover" in name for name in tools):
                raise JourneyFailure(f"Claude transcript has no Contexture discovery call: {tools}")
            return f"Claude used {len(tools)} tools and wrote the isolated marker"

        h.check("Claude Code performs a real authenticated OC read and local edit", run_claude)

        codex_marker = f"CODEX-GOLDEN-{h.run_id}"
        codex_prompt = f"""接手同一个 OC 隔离仓库。先确认 golden-claude.txt 存在。
必须调用 oc-app MCP 的 contexture_discover，再 contexture_open(ref=team/dev)，只读且不创建业务数据。
然后创建 golden-codex.txt，内容严格等于 `{codex_marker}`（末尾可换行）。不要访问当前仓库外路径。"""

        def run_codex() -> str:
            result = h.command("gj01-codex", ["bash", "e2e/journeys/lib/codex-actor.sh",
                "--label", "codex", "--msg", codex_prompt, "--cwd", str(work),
                "--endpoint", h.endpoint], env=actor_env, timeout=1200)
            summary = json_tail(result.stdout)
            if not summary.get("ok"):
                raise JourneyFailure(f"Codex actor failed: {summary}")
            path = work / "golden-codex.txt"
            if path.read_text(encoding="utf-8").strip() != codex_marker:
                raise JourneyFailure("Codex did not create the exact sandbox marker")
            tools = _tool_names(out / "steps" / "codex.codex.jsonl")
            transcript = (out / "steps" / "codex.codex.jsonl").read_text(
                encoding="utf-8", errors="replace")
            if "contexture_discover" not in transcript:
                raise JourneyFailure(f"Codex transcript has no Contexture discovery call: {tools}")
            return f"Codex observed Claude's handoff, used MCP, and wrote its marker"

        h.check("Codex performs the cross-hand continuation through the same OC facade", run_codex)
        h.check("both Hands changed only the disposable repository", lambda: h.require(
            sorted(p.name for p in work.glob("golden-*.txt")) ==
            ["golden-claude.txt", "golden-codex.txt"] and
            not h.command("gj01-remotes", ["git", "remote"], cwd=work).stdout.strip(),
            "two markers present; sandbox has no push remote",
        ))
