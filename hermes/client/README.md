# Independent Hermes client

This directory does not import OC Distribution. Run `python native.py --help`.
For native registration supply `--home <chosen-home> --endpoint <public-MCP-URL>`;
the default is preview-only, `--yes` explicitly writes one nonconflicting MCP entry.
Only PyYAML is required; credentials remain environment references, never copied.
Use the ordinary public MCP endpoint and authorization like any external Agent.

`oc-hermes-mock plan` invokes the independent mock operator. Runtime changes still
require that operator's explicit confirmation; this migration runs no containers.

`package_applier.py` is the historical transactional package adapter, retained for
explicit legacy repair, not imported by the product. `releases/` contains the two
unchanged historical archives and matching manifests. They are provenance/repair
artifacts, not current product releases and not a future recommended installer.
No migration deletes Home, credentials, sessions, databases or user metadata.

The legacy target descriptor lives under `../compat/distribution/targets/`.
Historical archives carry their exact offline remover for explicit repair; the
product remover deliberately refuses external ledgers rather than guessing Home.