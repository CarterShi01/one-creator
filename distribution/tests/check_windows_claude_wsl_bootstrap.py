#!/usr/bin/env python3
"""Static contract for the Windows Claude-to-WSL MCP facade."""

from __future__ import annotations

import subprocess
from pathlib import Path

from distribution.bundle.service import render_windows_launcher


ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    base = "https://oc.example.test"
    body = render_windows_launcher(base_url=base, default_agent="claude").decode("utf-8")
    assert "__OC_APP_BASE_URL__" not in body
    assert "__OC_PS_SRC_URL__" not in body
    assert "__OC_DEFAULT_AGENT__" not in body
    assert f'$script:OcBaseUrl = "{base}"' in body
    assert f'$script:OcSourceUrl = "{base}/oc.ps1?agent=claude"' in body
    assert "wsl.exe" in body
    assert "& wsl.exe -e bash -lc $Script" in body
    assert "& wsl.exe -- bash -lc" not in body
    assert "--defer-hand-adapter" in body
    assert 'Join-Path $HOME ".claude.json"' in body
    assert 'command = "wsl.exe"' in body
    assert 'mcp proxy --hand claude-code' in body
    assert 'return @("-e", "bash", "-lc"' in body
    assert "expectedCommand -and $expectedArgs" in body
    assert "Bearer" not in body
    for unsafe in ('https://oc.example.test/";whoami', "https://oc.example.test/a b"):
        try:
            render_windows_launcher(base_url=unsafe)
        except ValueError:
            pass
        else:
            raise AssertionError("unsafe Windows launcher URL was accepted")

    codex = render_windows_launcher(base_url=base, default_agent="codex").decode("utf-8")
    assert f'$script:OcSourceUrl = "{base}/oc.ps1?agent=codex"' in codex
    assert '$script:DefaultAgent = "codex"' in codex
    assert 'Join-Path $HOME ".codex\\config.toml"' in codex
    assert '[mcp_servers.`"oc-app`"]' in codex
    assert 'Get-WslBridgeArgs "codex"' in codex

    generic = render_windows_launcher(base_url=base, default_agent="mcp").decode("utf-8")
    assert render_windows_launcher(base_url=base).decode("utf-8") == generic
    assert f'$script:OcSourceUrl = "{base}/oc.ps1?agent=mcp"' in generic
    assert '$script:DefaultAgent = "mcp"' in generic
    assert 'oc.host-mcp-registration/1' in generic
    # The generic bridge resolves the selected Hand through Get-HostSpec at
    # runtime; unlike the dedicated Claude block it is not rendered as one
    # hard-coded command string.
    assert '"mcp" { return [PSCustomObject]@{ Agent = "mcp"; Hand = "mcp"' in generic
    assert 'Get-WslBridgeArgs (Get-HostSpec).Hand' in generic

    # This is the argv shape used after `wsl.exe -e`: bash receives its $0
    # sentinel followed by every bootstrap/join argument unchanged.
    forwarded = subprocess.run(
        ["bash", "-lc", 'printf "%s\\n" "$@"', "oc-windows",
         "--agent", "claude", "--defer-hand-adapter", "--code", "ABCD-EFGH-IJKL"],
        text=True, capture_output=True, check=True,
    ).stdout.splitlines()
    assert forwarded == [
        "--agent", "claude", "--defer-hand-adapter", "--code", "ABCD-EFGH-IJKL",
    ]

    shell = (ROOT / "distribution" / "cli" / "oc").read_text(encoding="utf-8")
    assert "--defer-hand-adapter" in shell
    assert "hand-adapter-mode" in shell
    assert "cmd_bootstrap()" in shell
    assert "cmd_enroll()" in shell
    assert "cmd_join()" in shell
    assert "cmd_agent()" not in shell
    print("Windows MCP facades: one core Client with Claude, Codex and generic adapters pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
