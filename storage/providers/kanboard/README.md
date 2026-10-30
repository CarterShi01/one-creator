# Kanboard recovery owner

`kanboard-owned` is the recovery boundary for the Work authority used by the
Personal runtime. It selects the stopped `db.sqlite` database and the complete
`files/` attachment tree. The fixed owner engine validates SQLite, hashes every
selected file, publishes encrypted recovery material, verifies a retrieved
copy, and restores only into an absent directory.

The upstream image owns `/var/www/app/data` as its `nginx` account while it is
running. Personal writer maintenance therefore stops and drains all services,
uses the same digest-pinned image to hand that bind mount back to the non-root
Instance owner, and only then starts owner capture. On resume the reviewed
upstream entrypoint returns the tree to its runtime account.

The `cache/` directory and `debug.log` are derived or operational data. Plugin
code and the image's separate SSL volume are not persisted by the Personal
Compose contract. API credentials remain in the Instance's private generated
configuration. None of those are represented as Work business content.

Use `recovery-sources.json` with a job whose `root` is the exact
`<instance>/data/kanboard` directory. Publication and key custody remain an
operator-selected recovery configuration; the source declaration contains no
credentials or deployment paths.
