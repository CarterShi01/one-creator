# LangBot connector

LangBot is the optional multi-IM transport adapter for Information Hermes. In
the current Feishu path it holds the long-lived platform connection, maps an
incoming message to the small transport envelope, and sends it to
`POST /information/inbound`.

```text
Feishu → LangBot → Information Hermes
                     ↓ InfoInteractionOfficer
                  OC App information Role
```

The `oc-forward` event listener calls `prevent_default()`, so LangBot does not
run its own LLM pipeline or produce a second reply. It has no OC token and
cannot create an Information Event, Project Task or delivery intent. Those
operations begin only when Information Hermes invokes the `information` Role
through OC App Contexture.

LangBot emits `MessageReceived` plugin events only after selecting a pipeline.
Bind the Lark bot to a transport-only pipeline with `one-creator/oc-forward`
as its sole plugin. The listener prevents the default stages before any model
call.

The compose file starts LangBot and its plugin runtime without LangBot Box.
Both join the Information Hermes network. Runtime state remains under `data/`;
there is no shared file inbox. The connector can be rebuilt independently of
Conversation, Team, Cron and Information Hermes.

Configuration:

- Provide the platform credentials required by the LangBot adapter.
- Provide the dedicated `OC_INFORMATION_HERMES_KEY`.
- Optionally set `OC_INFORMATION_HERMES_INTERNAL_URL`; the default is
  `http://information-hermes:8646`.
- Configure `group_id` in `oc-forward` to restrict accepted Feishu groups.
- The overlay mounts the Hermes key and group ID as Compose secrets because
  Linux plugin subprocesses do not inherit runtime env.
- Keep the LangBot LLM pipeline and Box disabled.

The Feishu adapter uses an outbound WebSocket connection, so it does not need
a public webhook. Port 5300 is bound to localhost for the management UI.
