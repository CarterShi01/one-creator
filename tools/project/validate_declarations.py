#!/usr/bin/env python3
"""Developer/CI wrapper for the Project declaration validator."""

from oc_app.bootstrap import declarations
from oc_app.modules.project.adapters import declaration_validator

declaration_validator.configure_declarations(declarations)
check = declaration_validator.check
main = declaration_validator.main

__all__ = ["check", "main"]


if __name__ == "__main__":
    raise SystemExit(main())
