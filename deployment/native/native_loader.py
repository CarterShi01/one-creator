"""Import the product modules that are linked into the native library.

A protected bundle carries no product ``.py`` files.  Every natively compiled
module lives in one shared library, ``product/_oc_native`` (see
:mod:`deployment.native.protect`), and this module is that library's own
entry point: importing ``_oc_native`` installs a finder that resolves the
product module names in ``_MODULES`` to the init functions inside the library.

To the rest of Python a module loaded this way looks like the source module it
was built from: the same ``__name__``, the same ``__file__`` location (the
path its ``.py`` file had, so data files beside it are found as before), the
same package ``__path__``, ``importlib.resources`` support and ``python -m``.

This file is compiled into the library with the table filled in by the build;
it is never part of the product source payload.
"""

from __future__ import annotations

import _imp
import os
import sys
from importlib.machinery import ModuleSpec

#: ``<bundle>/product`` and ``<bundle>/facade``: the two import roots.
_LIBRARY = os.path.abspath(__file__)
_ROOTS = (os.path.dirname(_LIBRARY),
          os.path.join(os.path.dirname(os.path.dirname(_LIBRARY)), "facade"))
#: module name -> (init symbol, is a package, source path under its root, root index).
#: A package directory that had no ``__init__`` module has no symbol: it stays
#: the namespace package it was.
_MODULES: dict = {}  # filled by deployment.native.protect
_RUN = compile("__spec__.loader.run(__spec__, __name__)\n", "<oc-native>", "exec")


class _Carrier:
    """What the extension machinery needs to find one init function."""

    __slots__ = ("name", "origin", "loader", "parent", "submodule_search_locations",
                 "cached", "has_location", "loader_state")

    def __init__(self, symbol):
        self.name = symbol
        self.origin = _LIBRARY
        self.loader = None
        self.parent = ""
        self.submodule_search_locations = None
        self.cached = None
        self.has_location = True
        self.loader_state = None


class NativeLoader:
    """Create one product module from its init function in the library."""

    def __init__(self, symbol, package):
        self._symbol = symbol
        self._package = package

    def _create(self, spec, name):
        module = _imp.create_dynamic(_Carrier(self._symbol))
        module.__name__ = name
        module.__loader__ = self
        module.__spec__ = spec
        module.__package__ = spec.parent
        module.__file__ = spec.origin
        if self._package:
            module.__path__ = list(spec.submodule_search_locations)
        return module

    def create_module(self, spec):
        return self._create(spec, spec.name)

    def exec_module(self, module):
        _imp.exec_dynamic(module)

    def run(self, spec, name):
        """Execute the module as ``name`` (``python -m``: ``__main__``)."""
        module = self._create(spec, name)
        sys.modules[name] = module
        _imp.exec_dynamic(module)

    def is_package(self, fullname):
        return self._package

    def get_code(self, fullname):
        return _RUN

    def get_source(self, fullname):
        return None

    def get_resource_reader(self, fullname):
        if not self._package:
            return None
        from importlib.resources.readers import FileReader

        return FileReader(_Location(_origin(_MODULES[fullname])))


class _Location:
    __slots__ = ("path",)

    def __init__(self, path):
        self.path = path


def _origin(entry):
    return os.path.join(_ROOTS[entry[3]], *entry[2].split("/"))


class NativeFinder:
    """Resolve exactly the module names that were compiled into the library."""

    @staticmethod
    def find_spec(fullname, path=None, target=None):
        entry = _MODULES.get(fullname)
        if entry is None:
            return None
        origin = _origin(entry)
        if entry[0] is None:
            spec = ModuleSpec(fullname, None, is_package=True)
            spec.submodule_search_locations = [os.path.dirname(origin)]
            return spec
        spec = ModuleSpec(fullname, NativeLoader(entry[0], entry[1]),
                          origin=origin, is_package=entry[1])
        spec.has_location = True
        if entry[1]:
            spec.submodule_search_locations = [os.path.dirname(origin)]
        return spec

    @staticmethod
    def invalidate_caches():
        return None


def adopt(name):
    """Replace the placeholder of a top-level package with its native module."""
    import importlib

    del sys.modules[name]
    importlib.import_module(name)


if not any(finder is NativeFinder for finder in sys.meta_path):
    sys.meta_path.insert(0, NativeFinder)
