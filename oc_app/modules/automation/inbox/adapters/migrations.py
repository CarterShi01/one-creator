"""One-way Message authority cutover from the historical inbox schema."""

from storage.migrations import Migration


MESSAGE_V1_SQL = r"""
CREATE TABLE IF NOT EXISTS message_cutover_intent (
  id            INTEGER PRIMARY KEY CHECK(id=1),
  recipient_ref TEXT NOT NULL
);
INSERT INTO message_cutover_intent(id,recipient_ref)
SELECT 1,oc_migration_input('message.recipient_ref')
WHERE (SELECT count(*) FROM founder_signal)>0;

CREATE TABLE message (
  message_id        TEXT PRIMARY KEY,
  recipient_ref     TEXT NOT NULL,
  producer_id       TEXT NOT NULL,
  source_event_key  TEXT NOT NULL,
  message_type      TEXT NOT NULL,
  kind              TEXT NOT NULL CHECK(kind IN ('action_required','update')),
  priority          TEXT NOT NULL CHECK(priority IN ('urgent','high','normal','low')),
  completion_policy TEXT NOT NULL CHECK(completion_policy IN ('source','acknowledge')),
  state             TEXT NOT NULL CHECK(state IN ('open','resolved','withdrawn')),
  occurred_at       TEXT NOT NULL,
  received_at       TEXT NOT NULL,
  resolved_at       TEXT,
  withdrawn_at      TEXT,
  revision          INTEGER NOT NULL CHECK(revision>=1),
  payload_digest    TEXT NOT NULL,
  doc               TEXT NOT NULL,
  UNIQUE(producer_id, source_event_key)
);
CREATE INDEX ix_message_inbox
  ON message(recipient_ref,state,priority,occurred_at DESC,message_id);
CREATE INDEX ix_message_producer
  ON message(producer_id,message_type,state,occurred_at DESC,message_id);

CREATE TABLE message_disposition (
  message_id       TEXT NOT NULL REFERENCES message(message_id),
  principal_ref    TEXT NOT NULL,
  read_at          TEXT,
  snoozed_until    TEXT,
  acknowledged_at  TEXT,
  updated_at       TEXT NOT NULL,
  revision         INTEGER NOT NULL CHECK(revision>=1),
  doc              TEXT NOT NULL,
  PRIMARY KEY(message_id, principal_ref)
);
CREATE INDEX ix_message_disposition_snooze
  ON message_disposition(principal_ref,snoozed_until,message_id);

CREATE TABLE message_command_receipt (
  receipt_ref      TEXT PRIMARY KEY,
  principal_ref    TEXT NOT NULL,
  idempotency_key  TEXT NOT NULL,
  message_id       TEXT NOT NULL REFERENCES message(message_id),
  operation        TEXT NOT NULL CHECK(operation IN ('read','snooze','acknowledge')),
  request_digest   TEXT NOT NULL,
  created_at       TEXT NOT NULL,
  result_doc       TEXT NOT NULL,
  UNIQUE(principal_ref, idempotency_key)
);

CREATE TABLE message_cutover_guard (
  valid INTEGER NOT NULL CHECK(valid=1)
);
INSERT INTO message_cutover_guard(valid)
SELECT CASE
  WHEN (SELECT count(*) FROM founder_signal)=0 THEN 1
  WHEN (SELECT count(*) FROM message_cutover_intent)=1
   AND EXISTS (
     SELECT 1 FROM message_cutover_intent intent
     JOIN oc_account_user account
       ON account.id=substr(intent.recipient_ref,length('principal://')+1)
     WHERE intent.id=1
       AND intent.recipient_ref GLOB 'principal://?*'
       AND account.role='owner' AND account.status='active'
   )
   AND NOT EXISTS (
     SELECT 1 FROM founder_signal
     WHERE length(signal_id)<>27 OR signal_id NOT GLOB 'fs_[0-9a-f]*'
        OR substr(signal_id,4) GLOB '*[^0-9a-f]*'
        OR state NOT IN ('open','resolved') OR json_valid(doc)<>1
        OR (producer_id,signal_type) NOT IN (
          ('automation.prefect','automation.hitl.waiting'),
          ('automation.prefect','automation.attempt.blocked'),
          ('automation.prefect','automation.attempt.completed'),
          ('automation.prefect','automation.dispatch.unroutable'),
          ('project.knowledge-promotion','project.knowledge-promotion.pending'),
          ('operations.health','operations.component.red'),
          ('operations.host-watchdog','operations.learning_observability.stale'),
          ('notebook.metadata','notebook.inbox.backlog'),
          ('idea_factory.daily','idea_factory.daily_top3')
        )
   )
   AND NOT EXISTS (
     SELECT 1 FROM founder_signal f, json_each(json_extract(f.doc,'$.subject_refs')) ref
     WHERE ref.type<>'text' OR NOT (
       ref.value LIKE 'automation://_%' OR ref.value LIKE 'cockpit://_%'
       OR ref.value LIKE 'information://_%' OR ref.value LIKE 'kanban://_%'
       OR ref.value LIKE 'notebook://_%' OR ref.value LIKE 'oc-app://_%'
       OR ref.value LIKE 'operations://_%' OR ref.value LIKE 'principal://_%'
       OR ref.value LIKE 'project://_%' OR ref.value LIKE 'project-knowledge://_%'
       OR ref.value LIKE 'repo://_%' OR ref.value LIKE 'session://_%'
       OR ref.value LIKE 'task://_%' OR ref.value LIKE 'workbench://_%'
     )
   )
   AND NOT EXISTS (
     SELECT 1 FROM founder_signal
     WHERE json_type(doc,'$.subject_refs')<>'array'
        OR (json_array_length(json_extract(doc,'$.subject_refs'))=0 AND NOT (
          json_extract(doc,'$.evidence_ref.href') LIKE 'automation://_%'
          OR json_extract(doc,'$.evidence_ref.href') LIKE 'cockpit://_%'
          OR json_extract(doc,'$.evidence_ref.href') LIKE 'information://_%'
          OR json_extract(doc,'$.evidence_ref.href') LIKE 'kanban://_%'
          OR json_extract(doc,'$.evidence_ref.href') LIKE 'notebook://_%'
          OR json_extract(doc,'$.evidence_ref.href') LIKE 'oc-app://_%'
          OR json_extract(doc,'$.evidence_ref.href') LIKE 'operations://_%'
          OR json_extract(doc,'$.evidence_ref.href') LIKE 'principal://_%'
          OR json_extract(doc,'$.evidence_ref.href') LIKE 'project://_%'
          OR json_extract(doc,'$.evidence_ref.href') LIKE 'project-knowledge://_%'
          OR json_extract(doc,'$.evidence_ref.href') LIKE 'repo://_%'
          OR json_extract(doc,'$.evidence_ref.href') LIKE 'session://_%'
          OR json_extract(doc,'$.evidence_ref.href') LIKE 'task://_%'
          OR json_extract(doc,'$.evidence_ref.href') LIKE 'workbench://_%'
        ))
   )
  THEN 1
  ELSE 0
END;

INSERT INTO message(
  message_id,recipient_ref,producer_id,source_event_key,message_type,kind,priority,
  completion_policy,state,occurred_at,received_at,resolved_at,withdrawn_at,revision,
  payload_digest,doc
)
SELECT
  'msg_' || substr(signal_id,4),
  (SELECT recipient_ref FROM message_cutover_intent WHERE id=1),
  producer_id,source_event_id,signal_type,
  CASE json_extract(doc,'$.mode') WHEN 'action_required' THEN 'action_required' ELSE 'update' END,
  CASE severity WHEN 'critical' THEN 'urgent' WHEN 'high' THEN 'high'
                WHEN 'ok' THEN 'low' ELSE 'normal' END,
  CASE json_extract(doc,'$.resolution') WHEN 'acknowledge' THEN 'acknowledge' ELSE 'source' END,
  state,occurred_at,received_at,resolved_at,NULL,
  CASE state WHEN 'resolved' THEN 2 ELSE 1 END,
  payload_digest,
  json_object(
    'schema','oc.message/1',
    'message_id','msg_' || substr(signal_id,4),
    'ref','message://msg_' || substr(signal_id,4),
    'recipient_ref',(SELECT recipient_ref FROM message_cutover_intent WHERE id=1),
    'producer_id',producer_id,
    'source_event_key',source_event_id,
    'message_type',signal_type,
    'kind',CASE json_extract(doc,'$.mode') WHEN 'action_required' THEN 'action_required' ELSE 'update' END,
    'priority',CASE severity WHEN 'critical' THEN 'urgent' WHEN 'high' THEN 'high'
                             WHEN 'ok' THEN 'low' ELSE 'normal' END,
    'summary',json_extract(doc,'$.summary'),
    'instruction',coalesce(json_extract(doc,'$.guide'),''),
    'subject_refs',json(coalesce(json_extract(doc,'$.subject_refs'),'[]')),
    'evidence_refs',CASE WHEN (
      json_extract(doc,'$.evidence_ref.href') LIKE 'automation://_%'
      OR json_extract(doc,'$.evidence_ref.href') LIKE 'cockpit://_%'
      OR json_extract(doc,'$.evidence_ref.href') LIKE 'information://_%'
      OR json_extract(doc,'$.evidence_ref.href') LIKE 'kanban://_%'
      OR json_extract(doc,'$.evidence_ref.href') LIKE 'notebook://_%'
      OR json_extract(doc,'$.evidence_ref.href') LIKE 'oc-app://_%'
      OR json_extract(doc,'$.evidence_ref.href') LIKE 'operations://_%'
      OR json_extract(doc,'$.evidence_ref.href') LIKE 'principal://_%'
      OR json_extract(doc,'$.evidence_ref.href') LIKE 'project://_%'
      OR json_extract(doc,'$.evidence_ref.href') LIKE 'project-knowledge://_%'
      OR json_extract(doc,'$.evidence_ref.href') LIKE 'repo://_%'
      OR json_extract(doc,'$.evidence_ref.href') LIKE 'session://_%'
      OR json_extract(doc,'$.evidence_ref.href') LIKE 'task://_%'
      OR json_extract(doc,'$.evidence_ref.href') LIKE 'workbench://_%'
    ) THEN json_array(json_extract(doc,'$.evidence_ref.href'))
      ELSE json_array((
        SELECT ref.value FROM json_each(json_extract(doc,'$.subject_refs')) ref
        ORDER BY CAST(ref.key AS INTEGER) DESC LIMIT 1
      )) END,
    'completion_policy',CASE json_extract(doc,'$.resolution')
                          WHEN 'acknowledge' THEN 'acknowledge' ELSE 'source' END,
    'state',state,'occurred_at',occurred_at,'received_at',received_at,
    'resolved_at',resolved_at,'withdrawn_at',NULL,'withdraw_reason',NULL,
    'revision',CASE state WHEN 'resolved' THEN 2 ELSE 1 END,
    'payload_digest',payload_digest
  )
FROM founder_signal;

INSERT INTO message_disposition(
  message_id,principal_ref,read_at,snoozed_until,acknowledged_at,updated_at,revision,doc
)
SELECT
  m.message_id,m.recipient_ref,
  CASE WHEN json_extract(mark.value,'$.state')='done' THEN m.received_at ELSE NULL END,
  CASE WHEN json_extract(mark.value,'$.state')='snoozed'
       THEN strftime('%Y-%m-%dT%H:%M:%fZ',json_extract(mark.value,'$.until')/1000.0,'unixepoch')
       ELSE NULL END,
  CASE WHEN json_extract(mark.value,'$.state')='done' AND m.completion_policy='acknowledge'
       THEN m.received_at ELSE NULL END,
  m.received_at,1,
  json_object(
    'schema','oc.message-disposition/1','message_ref','message://' || m.message_id,
    'principal_ref',m.recipient_ref,
    'read_at',CASE WHEN json_extract(mark.value,'$.state')='done' THEN m.received_at ELSE NULL END,
    'snoozed_until',CASE WHEN json_extract(mark.value,'$.state')='snoozed'
       THEN strftime('%Y-%m-%dT%H:%M:%fZ',json_extract(mark.value,'$.until')/1000.0,'unixepoch')
       ELSE NULL END,
    'acknowledged_at',CASE
       WHEN json_extract(mark.value,'$.state')='done' AND m.completion_policy='acknowledge'
       THEN m.received_at ELSE NULL END,
    'updated_at',m.received_at,'revision',1
  )
FROM oc_account_user u, json_each(json_extract(u.preferences,'$.cockpit_triage.marks')) mark
JOIN message m ON m.message_id='msg_' || substr(mark.key,4)
WHERE 'principal://' || u.id=m.recipient_ref;

UPDATE message
SET state='resolved',
    resolved_at=coalesce((SELECT acknowledged_at FROM message_disposition d
                          WHERE d.message_id=message.message_id
                            AND d.principal_ref=message.recipient_ref),received_at),
    revision=revision+1,
    doc=json_set(
      doc,
      '$.state','resolved',
      '$.resolved_at',coalesce((SELECT acknowledged_at FROM message_disposition d
                                WHERE d.message_id=message.message_id
                                  AND d.principal_ref=message.recipient_ref),received_at),
      '$.revision',revision+1
    )
WHERE completion_policy='acknowledge'
  AND state='open'
  AND EXISTS (
    SELECT 1 FROM message_disposition d
    WHERE d.message_id=message.message_id
      AND d.principal_ref=message.recipient_ref
      AND d.acknowledged_at IS NOT NULL
  );

UPDATE oc_account_user
SET preferences=json_remove(preferences,'$.cockpit_triage')
WHERE json_type(preferences,'$.cockpit_triage') IS NOT NULL;

DROP INDEX ix_founder_signal_attention;
DROP INDEX ix_founder_signal_group;
DROP INDEX ix_founder_signal_producer;
DROP TABLE founder_signal;
DROP TABLE message_cutover_guard;
DROP TABLE message_cutover_intent;
"""


# Notebook left the product, and with it the only producer that could resolve
# its inbox-backlog Messages.  Withdraw the open ones so they do not stay in
# the inbox forever; resolved and withdrawn history is kept unchanged.
MESSAGE_V2_RETIRE_NOTEBOOK_SQL = r"""
UPDATE message
SET state='withdrawn',
    withdrawn_at=strftime('%Y-%m-%dT%H:%M:%SZ','now'),
    revision=revision+1,
    doc=json_set(doc,
      '$.state','withdrawn',
      '$.withdrawn_at',strftime('%Y-%m-%dT%H:%M:%SZ','now'),
      '$.withdraw_reason','producer-retired',
      '$.revision',revision+1)
WHERE producer_id='notebook.metadata'
  AND message_type='notebook.inbox.backlog'
  AND state='open';
"""


def schema_contributions() -> tuple[Migration, ...]:
    return (Migration(
        "message.v1", "message", 1, MESSAGE_V1_SQL,
        ("founder.communication.v1", "account.v1"),
    ),)


def retired_notebook_contribution() -> Migration:
    """Appended after the historical registry prefix (see bootstrap.storage)."""
    return Migration(
        "message.v2", "message", 2, MESSAGE_V2_RETIRE_NOTEBOOK_SQL, ("message.v1",),
    )


__all__ = ["MESSAGE_V1_SQL", "MESSAGE_V2_RETIRE_NOTEBOOK_SQL",
           "retired_notebook_contribution", "schema_contributions"]
