"""OC hand-side automation runner.

The installed compatibility launcher keeps the historical file path while the
implementation lives in this package.
"""

def main(argv):
    """Load the full worker CLI only when the worker launcher is invoked.

    The separately deployed relay imports this package too, but it owns only
    Gateway transport and must not acquire worker persistence dependencies as
    an import-time side effect.
    """

    from .cli import main as cli_main

    return cli_main(argv)

__all__ = ["main"]
