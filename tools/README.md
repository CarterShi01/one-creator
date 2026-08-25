# Repository tools

`tools/` is a development boundary, not an application layer.  Files here may
be invoked by a developer, CI, a build, or a one-time migration.  They may depend
on OC App public/composition APIs, but production code must never depend on them.

Allowed:

- architecture and contract checks;
- deterministic generators and validators;
- build/release utilities;
- one-time migration commands.

Forbidden:

- daemons, HTTP servers, cron workers, or production entry points;
- domain policy or an authoritative Storage write path;
- imports of `tools.*` from `oc_app`, `distribution`, `ops`, or another runtime
  root;
- Compose or lifecycle commands that execute a file under `tools/`.

Production CLI, worker, and protocol entry points belong in `oc_app/hosts/`.
Concrete external-state implementations belong in a module's `adapters/`.
