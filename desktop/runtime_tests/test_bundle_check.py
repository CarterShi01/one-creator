import io
import json
import unittest
from unittest.mock import patch

from desktop.runtime import main


class BundleCheckTests(unittest.TestCase):
    def test_dependency_checks_do_not_open_user_product_state(self):
        output = io.StringIO()
        with patch("desktop.runtime.default_state_root", side_effect=AssertionError("Must not open user state")):
            code = main(["--check-bundle"], stdin=io.BytesIO(b""), stdout=output)
        self.assertEqual(code, 0, output.getvalue())
        response = json.loads(output.getvalue())
        self.assertTrue(response["ok"])
        self.assertFalse(response["result"]["frozen"])
        self.assertIn("json-schema-validation", response["result"]["checks"])
        self.assertGreater(response["result"]["agentCount"], 0)


if __name__ == "__main__":
    unittest.main()
