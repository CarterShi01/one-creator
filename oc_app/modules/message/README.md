# Message

Message owns durable, principal-addressed attention. It is not a conversation,
Session, transcript, notification transport, or business workflow authority.
Human HTTP and Runtime MCP are peer adapters over `MessageApplication`.

Producers receive a composition-bound `MessageSink`. Agents and humans may only
read and dispose Messages addressed to their authenticated principal. No Message
operation creates, wakes, selects, or writes an Agent Session.
