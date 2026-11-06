# Opt-in OC integration tests

These tests require an OC checkout and its public runtime fixture. They are
not Hermes independent default tests and must be selected explicitly.
Loopback fixtures bind port zero, avoiding a shared fixed runner port.

The actual sender suite uses the real Hermes MCP client, translator and
durable outbox. It reaches OC through public HTTP, retaining four-contract
schema, disclosure, auth, ownership, replay, sequence and terminal-state tests.
Only the fixture assembles the OC server; no native business code calls OC
private application modules.

The stage-two owned matrix selects `test_resident_public_mcp`,
`check_reported_outbox` and `check_reported_domain`. These exercise the native
sender, durable replay and four-contract domain projection over public MCP;
none require the old OC private plugins in compat. Historical `check_legacy_jobs`,
`check_resident_domain`, `check_resident_hermes` and `check_schedule_transport`
are not stage-two gates and require the separately archived compatibility tree.
Migration/backup CLI fixtures in compat are archived, not product commands;
the default Catalog intentionally rejects their undeclared native Homes.