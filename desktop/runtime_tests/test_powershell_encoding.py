from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.name == "nt", "Windows PowerShell 5 is a Windows-native acceptance check")
class PowerShellEncodingTests(unittest.TestCase):
    def test_wsl_resource_path_with_unicode_uses_the_production_converter(self):
        wsl = shutil.which("wsl.exe")
        if wsl is None:
            self.skipTest("No WSL executable for native interop acceptance")
        source = ROOT / "distribution" / "cli" / "oc.ps1"
        powershell = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        with tempfile.TemporaryDirectory(prefix="oc-wsl-unicode-") as directory:
            resource = Path(directory) / "含空格 的目录" / "bridge.pyz"
            resource.parent.mkdir()
            resource.write_bytes(b"explicit-path-fixture")
            available = subprocess.run(
                [wsl, "--exec", "wslpath", "-a", "-u", str(resource)],
                capture_output=True, timeout=30, check=False,
            )
            if available.returncode != 0:
                self.skipTest("No usable WSL distribution/path converter for native interop acceptance")
            script = r"""
$ErrorActionPreference = "Stop"
$tokens = $null
$errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile(#SOURCE#, [ref]$tokens, [ref]$errors)
if ($errors.Count) { throw "Invalid facade source" }
$converter = $ast.Find({
    param($node)
    $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq "ConvertTo-OcWslPath"
}, $true)
. ([scriptblock]::Create($converter.Extent.Text))
[Console]::OutputEncoding = [Text.Encoding]::GetEncoding(437)
$before = [Console]::OutputEncoding.CodePage
$converted = ConvertTo-OcWslPath #RESOURCE#
if (-not $converted.Contains("含空格 的目录/bridge.pyz")) { throw "Unicode resource path was corrupted" }
if ([Console]::OutputEncoding.CodePage -ne $before) { throw "Caller encoding was not restored" }
"""
            for key, value in {"SOURCE": source, "RESOURCE": resource}.items():
                script = script.replace(f"#{key}#", "'" + str(value).replace("'", "''") + "'")
            encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
            result = subprocess.run(
                [str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                capture_output=True, encoding="utf-8", errors="replace", timeout=45, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_installed_facade_and_existing_unicode_configuration_remain_readable(self):
        source = ROOT / "distribution" / "cli" / "oc.ps1"
        powershell = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        with tempfile.TemporaryDirectory(prefix="oc-ps5-encoding-") as directory:
            target = Path(directory) / "含空格 的目录"
            target.mkdir()
            installed = target / "oc.ps1"
            config = target / "config.json"
            script = r"""
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = New-Object Text.UTF8Encoding -ArgumentList $false
$tokens = $null
$errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile(#SOURCE#, [ref]$tokens, [ref]$errors)
if ($errors.Count) { throw "Source facade is not compatible with Windows PowerShell 5" }
$writer = $ast.Find({
    param($node)
    $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq "Write-Utf8File"
}, $true)
. ([scriptblock]::Create($writer.Extent.Text))
$body = [IO.File]::ReadAllText(#SOURCE#, [Text.Encoding]::UTF8).TrimStart([char]0xFEFF)
Write-Utf8File #INSTALLED# $body $true
$null = [System.Management.Automation.Language.Parser]::ParseFile(#INSTALLED#, [ref]$tokens, [ref]$errors)
if ($errors.Count) { throw "Installed facade lost its required encoding" }
Write-Utf8File #CONFIG# '{"项目":"保留"}'
$value = Get-Content -Raw -Encoding UTF8 #CONFIG# | ConvertFrom-Json
if ($value.项目 -ne "保留") { throw "User configuration changed during UTF-8 round trip" }
Write-Output "Windows PowerShell 5 encoding verified"
"""
            for key, value in {"SOURCE": source, "INSTALLED": installed, "CONFIG": config}.items():
                script = script.replace(f"#{key}#", "'" + str(value).replace("'", "''") + "'")
            encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
            result = subprocess.run(
                [str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                capture_output=True, encoding="utf-8", errors="replace", timeout=30, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(installed.read_bytes().startswith(b"\xef\xbb\xbf"))
            self.assertFalse(config.read_bytes().startswith(b"\xef\xbb\xbf"))
            self.assertEqual(json.loads(config.read_text(encoding="utf-8")), {"项目": "保留"})


if __name__ == "__main__":
    unittest.main()
