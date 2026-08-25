# Archived migration datasets

This directory is not a Python package and contains no OC App runtime code.
Only two non-runtime datasets remain here because they contain binary files or
pinned gitlinks that cannot be represented as ordinary application modules:

- `team/assets/reference`: third-party research snapshots;
- `notebook/vault`: an imported Notebook migration fixture.

Production imports, declarations, repositories, and authority paths must never
point here. New code belongs in `oc_app/modules`; Contexture declarations belong
in `oc_app/capabilities`.
