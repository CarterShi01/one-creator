"""Goal and Area declaration domain.

The read gate is the classes in `goal.model`; there is no `api.py`.

`model` is deliberately not imported here: importing the `goal` package must have
no side effects, and importing model reads YAML. Consumers write
`from goal.model import Goal` explicitly.
"""
