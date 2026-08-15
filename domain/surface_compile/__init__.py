"""DomainSurface v2 compiler.

The package is named ``surface_compile`` instead of ``compile`` because
``domain.compile`` is the long-standing public Manager decorator.  A Python
subpackage with that name overwrites the package attribute and breaks every
concrete Manager importing ``from domain import compile``.
"""
