"""Project Intent first-class citizen (ADR 0109).

The physical directory deliberately follows the first-class citizen name.  Python
callers use ``importlib.import_module('project-intent.manager')`` so the public
domain name does not acquire a second underscore alias.
"""
