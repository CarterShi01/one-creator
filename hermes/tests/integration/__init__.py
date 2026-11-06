"""Explicit OC integration selection only; independent discovery skips this tree."""

def load_tests(loader, tests, pattern):
    import unittest
    return unittest.TestSuite()