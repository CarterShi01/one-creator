"""Project Intent first-class citizen.

The citizen is named ``project-intent`` and keeps that name everywhere it is
addressed: ``domain://project-intent``, ``project-intent://<project>/<node>``,
``project_intent_*`` tools. Only its directory lives here, under the Project it
can never exist outside of — a domain's identity is a flat id that cannot carry
a path segment, so nothing about the name follows the directory. Where the
directory is, is declared once in ``domain/compiler/discover.py``.

The move also retires an import hack: a hyphen is not a Python identifier, so
callers had to reach the modules through ``importlib.import_module`` by string.
``project.intent.manager`` is an ordinary import.
"""
