"""Opt-in durable Hermes outbox against OC public HTTP, never legacy plugins."""
import unittest

from hermes.tests.integration.test_resident_public_mcp import ActualHermesSenderTests


def main():
    suite = unittest.TestSuite([ActualHermesSenderTests(
        "test_outbox_interleaving_and_lost_ack_restart")])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return int(not result.wasSuccessful())


if __name__ == "__main__":
    raise SystemExit(main())