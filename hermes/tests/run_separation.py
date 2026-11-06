"""One-shot isolated test runner for this worktree, safe in shared terminals."""
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    suite = unittest.TestSuite()
    for name in ("hermes.tests.test_separation", "ops.tests.test_external_agent_separation",
                 "hermes.tests.test_information_inbound", "hermes.tests.test_notebook_client",
                 "hermes.tests.test_assistant_client", "hermes.tests.test_bridge_completion",
                 "hermes.tests.test_report_delivery", "hermes.tests.test_mock_startup",
                 "hermes.tests.test_safety_regressions"):
        suite.addTests(unittest.defaultTestLoader.loadTestsFromName(name))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(not result.wasSuccessful())