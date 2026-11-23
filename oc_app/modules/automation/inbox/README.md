# Inbox (Automation)

The Inbox component of Automation (formerly the Message module) owns durable,
principal-addressed attention. It is not a conversation, Session, transcript,
notification transport, or business workflow authority. Human HTTP and Runtime
MCP are peer adapters over `MessageApplication`.

Producers outside Automation receive a composition-bound `MessageSink`
(`oc_app.modules.automation.api.producer`) from `AutomationModule.message_sink`.
Agents and humans may only read and dispose Messages addressed to their
authenticated principal. No Message operation creates, wakes, selects, or writes
an Agent Session.

`adapters/change_notices.py` turns an Agent-made resource change into one
low-priority Message for that Agent's owner; `assembly.py` subscribes it.
