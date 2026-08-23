#!/usr/bin/env python3
"""Distribution's bootstrap endpoint is independent of the retired service."""
from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.request


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PORT = 18951
env = {**os.environ, "OC_DISTRIBUTION_URL": f"http://127.0.0.1:{PORT}",
       "OC_APP_MCP_URL": "http://127.0.0.1:8940"}
server = subprocess.Popen([sys.executable, "distribution/bundle/bundle_server.py", "--host", "127.0.0.1", "--port", str(PORT)],
                          cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(30):
        try:
            script = urllib.request.urlopen(f"http://127.0.0.1:{PORT}/oc", timeout=1).read().decode()
            break
        except OSError:
            time.sleep(0.1)
    else:
        raise AssertionError("Distribution server did not start")
    assert "__OC_DISTRIBUTION_URL__" not in script
    assert "__OC_APP_MCP_URL__" not in script
    assert f"http://127.0.0.1:{PORT}" in script
    assert "http://127.0.0.1:8940" in script
    assert urllib.request.urlopen(f"http://127.0.0.1:{PORT}/bundle/cc", timeout=3).status == 200
    admission = urllib.request.urlopen(f"http://127.0.0.1:{PORT}/admission", timeout=3).read().decode()
    assert '"principals"' in admission and '"token"' not in admission
finally:
    server.terminate()
    server.wait(timeout=3)

print("Distribution bundle endpoint: standalone bootstrap and release routes pass")
