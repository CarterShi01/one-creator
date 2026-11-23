# Automation

One module with internal components; each component has its own layers.

| Component | Owns |
|---|---|
| `inbox/` | Messages, dispositions, command receipts, the Message type catalog, Agent-change notices |
| `router/` | The router seat (中控), its definition, decisions, `waiting_on` and attention, the wake gate |
| `delivery/` | Browser push subscriptions and sending, the Agent wake channel, notification plugins (`delivery/api`) |
| `sources/` | External events, triage, outbox delivery, the connection catalog; one Message per received event |
| `reports/` | What Agents report: Provider observations, automation definitions and runs |

`api/producer.py` is the only thing other modules import: the `MessageSink`
producer port (and `MessageConflict`). `api/facade.py` is the `AutomationModule`
Protocol the composition root holds. Both are leaves.

`assembly.py` builds the components and draws the lines between them: the
Router reads the Inbox through injected callables, never by import, and its
`RouterWakeGate` implements Delivery's `WakeGate` port; the Inbox's publish
observer is Delivery's fanout; Sources writes its event notice through an
ordinary `MessageSink`; Reports checks result refs through a closure drawn
here. The composition root passes in only cross-module ports (Account, Audit,
Work, Project, the change publisher, the storage factory, the clock and the
caller).

Components import only their own code, `automation.api`, and the `api` of a
component they are allowed to use; `oc_app.tests.check_automation` enforces it.
