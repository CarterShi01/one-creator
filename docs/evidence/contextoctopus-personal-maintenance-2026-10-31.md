# ContextOctopus Personal writer-maintenance evidence

Date: 2026-10-31

Language: English is authoritative

Scope: the Deployment-owned pause/drain/resume boundary used by Personal
backup. This evidence does not claim restore cutover or release publication.

## Accepted boundary

`deployment/personal_maintenance.py` accepts only the closed Personal service
set: edge, Panel, OC App, Kanboard and OpenViking. Before backup capture it:

1. asks Compose for the effective service set and rejects missing, duplicate or
   additional services;
2. stops all five with a bounded timeout;
3. reads all container observations and requires `State=exited` plus
   `ExitCode=0` for each service;
4. returns the exact release/Instance/operation-bound
   `paused-and-drained` receipt expected by the backup coordinator.

On every capture path the coordinator invokes resume. Resume uses `up --wait`,
then requires all five services to be running and healthy (or to have no
declared health check) before returning `resumed`. A non-zero exit, unknown
service, malformed observation, failed start or unhealthy service fails closed.

## Executed evidence

The deployment selftest passed with array and JSON-lines Compose observations,
an exact enter/exit command oracle, clean pause/resume receipts, rejection of a
simulated OpenViking exit 137, CLI selection for a full Personal release, and
the existing capture-failure/automatic-resume evidence.

The opt-in `deployment/tests/live_personal_maintenance.py` then ran as the
non-production `ubuntu` owner on the isolated `l3-host`:

- Docker Engine 29.6.1;
- Docker Compose 5.2.0;
- no pre-existing `contextoctopus` Compose project;
- five temporary BusyBox services with real health checks and graceful signal
  handling;
- no published port, paid provider or production volume.

The final result was:

```json
{"clean_exit_required":true,"ok":true,"pause_state":"paused-and-drained","resume_state":"resumed","schema":"contextoctopus.personal-maintenance-live/1","services":5}
```

The test removed its fixed Compose project, network, containers and temporary
directory. The post-cleanup project query was empty. Isolated restore business
probing, explicit cutover and automatic original-runtime rollback were later
closed by `contextoctopus-personal-restore-cutover-2026-10-31.md`; writer
maintenance and restore cutover are no longer publication blockers.
