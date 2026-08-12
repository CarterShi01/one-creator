"""Team declaration domain: Role / Resource declarations and their body sidecars.

`model` is deliberately not imported here, as with `goal/__init__.py`: importing
the `team` package must have no side effects, and importing model reads YAML.
Consumers write `from team.model import Role` explicitly.
"""
