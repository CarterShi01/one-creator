import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from deployment.server_acquisition import render_bootstrap


@unittest.skipIf(os.name == "nt", "The server bootstrap executes on Linux")
class ServerBootstrapTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.home = self.root / "home"
        self.home.mkdir(mode=0o700)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.payload = self.root / "payload"
        self.payload.write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$@" > "$OC_CAPTURE"\n')
        for name, source in {
            "docker": "#!/bin/sh\nexit 0\n",
            "curl": '#!/bin/bash\nwhile (( $# )); do if [[ "$1" == --output ]]; then shift; output="$1"; fi; shift; done\ncp "$OC_PAYLOAD" "$output"\nprintf "%s" "${OC_HTTP_STATUS:-200}"\n',
        }.items():
            path = self.bin / name
            path.write_text(source)
            path.chmod(0o700)
        base = "https://oc.enjoyapier.cloud/releases/personal/1.2.3/"
        self.script = self.root / "install.sh"
        self.script.write_bytes(render_bootstrap({
            "version": "1.2.3",
            "installer_sha256": hashlib.sha256(self.payload.read_bytes()).hexdigest(),
            "installer_url": base + "contextoctopus-installer-1.2.3",
            "release_url": base + "contextoctopus-personal-1.2.3.tar.gz",
        }, self.payload.stat().st_size, "https://oc.enjoyapier.cloud"))
        self.capture = self.root / "argv"
        self.env = {**os.environ, "HOME": str(self.home), "PATH": f"{self.bin}:{os.environ['PATH']}",
                    "OC_PAYLOAD": str(self.payload), "OC_CAPTURE": str(self.capture)}

    def execute(self, operation="connection"):
        return subprocess.run(["bash", str(self.script), operation], env=self.env, capture_output=True, text=True, timeout=10)

    def test_nonsecret_connection_uses_the_verified_persistent_installer(self):
        result = self.execute()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.capture.read_text().splitlines(), ["connection", "--target", "existing-server"])
        cached = self.home / ".contextoctopus/installer-cache/1.2.3/contextoctopus-installer"
        self.assertEqual(cached.read_bytes(), self.payload.read_bytes())
        self.assertIn(str(cached), result.stderr)

    def test_changed_bytes_or_redirect_never_execute(self):
        self.payload.write_text("x" * self.payload.stat().st_size)
        result = self.execute()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("checksum", result.stderr)
        self.assertFalse(self.capture.exists())
        self.payload.write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$@" > "$OC_CAPTURE"\n')
        self.env["OC_HTTP_STATUS"] = "302"
        result = self.execute()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("redirects", result.stderr)
        self.assertFalse(self.capture.exists())

    def test_unknown_cached_file_is_not_replaced(self):
        self.assertEqual(self.execute().returncode, 0)
        self.capture.unlink()
        cached = self.home / ".contextoctopus/installer-cache/1.2.3/contextoctopus-installer"
        cached.write_text("unknown")
        result = self.execute()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(cached.read_text(), "unknown")
        self.assertFalse(self.capture.exists())

    def test_no_controlling_terminal_fails_before_any_install(self):
        result = self.execute("install")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("terminal", result.stderr.lower())
        self.assertFalse(self.capture.exists())

    def test_piped_bootstrap_recovers_ssh_terminal_input(self):
        import fcntl
        import termios

        master, slave = os.openpty()
        def terminal():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)
        try:
            process = subprocess.Popen(
                ["bash", "-c", 'cat "$1" | bash', "oc-bootstrap-test", str(self.script)],
                stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env,
                preexec_fn=terminal, text=True,
            )
            stdout, stderr = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0, stdout + stderr)
            argv = self.capture.read_text().splitlines()
            self.assertEqual(argv[:3], ["install", "--target", "existing-server"])
            self.assertIn("--no-open-browser", argv)
            self.assertIn("--apply", argv)
        finally:
            os.close(master)
            os.close(slave)
