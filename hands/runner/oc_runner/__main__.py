"""Allow ``python -m oc_runner`` in source and installed bundles."""

import sys

from .cli import main


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
