# Automation

One module with internal components; each component has its own layers.

| Component | Owns |
|---|---|
| `inbox/` | Messages, dispositions, command receipts, the Message type catalog, Agent-change notices |
| `router/` | The router seat (中控), its definition, decisions, `waiting_on` and attention, the wake gate |

`api/producer.py` is the only thing other modules import: the `MessageSink`
producer port (and `MessageConflict`). `api/facade.py` is the `AutomationModule`
Protocol the composition root holds. Both are leaves.

`assembly.py` builds the components and draws the lines between them: the
Router reads the Inbox through injected callables, never by import. The
composition root passes in only cross-module ports (Account, Audit, Work, the
change publisher, the storage factory, the clock and the caller).

Components import only their own code, `automation.api`, and the `api` of a
component they are allowed to use; `oc_app.tests.check_automation` enforces it.
